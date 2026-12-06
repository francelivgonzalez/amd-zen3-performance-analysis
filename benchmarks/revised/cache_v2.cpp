// Experiment A - Cache Capacity and Memory Latency
// Contributor: Franceli Gonzalez
//
// Measures dependent-load latency across different working-set
// sizes using AMD Zen 3 hardware performance counters.

#include <algorithm>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <numeric>
#include <random>
#include <vector>
#include <string>
#include <string_view>
#include <fstream>
#include <cstdlib>
#include <stdexcept>

using namespace std;

// Sends a command to perf and waits for acknowledgment.
void perf_control(
    ofstream& control,
    ifstream& ack,
    const char* command
) {
    control << command << endl;

    string response;

    // Read the acknowledgment from perf.
    if (!getline(ack, response)) {
        throw runtime_error("Unable to read perf acknowledgment");
    }

    // Remove null characters left by perf's control protocol.
    response.erase(
        remove(response.begin(), response.end(), '\0'),
        response.end()
    );

    if (response != "ack") {
        throw runtime_error("Invalid perf acknowledgment");
    }
}

int main(int argc, char* argv[]) {

    // Validate the working-set size.
    if (argc != 2) {
        cerr << "Usage: " << argv[0]
             << " working_set_bytes\n";
        return 1;
    }

    const string_view argument(argv[1]);
    const char* end = argument.data() + argument.size();

    uint32_t bytes = 0;

    const auto parsed = from_chars(
        argument.data(), end, bytes
    );

    if (parsed.ec != errc{} ||
        parsed.ptr != end ||
        bytes < sizeof(uint32_t) ||
        bytes % sizeof(uint32_t) != 0) {

        cerr << "Working-set size must be a positive "
             << "multiple of 4.\n";
        return 1;
    }

    // Each element occupies 4 bytes.
    const auto entries = bytes / sizeof(uint32_t);

    vector<uint32_t> next(entries);

    // Generate a reproducible pseudorandom access pattern.
    // Connect the shuffled indices into one closed cycle.
    {
        vector<uint32_t> order(entries);

        iota(order.begin(), order.end(), 0u);

        mt19937 generator(42);
        shuffle(order.begin(), order.end(), generator);

        for (size_t i = 1; i < order.size(); ++i) {
            next[order[i - 1]] = order[i];
        }

        next[order.back()] = order.front();
    }

    constexpr uint64_t steps = 10'000'000;
    uint32_t index = 0;

    // Traverse the working set once before measurement
    // to reduce cold-cache effects.
    for (uint64_t i = 0; i < entries; ++i) {
        index = next[index];
    }

    // Connect to perf control and acknowledgment pipes.
    const char* ctl_path = getenv("PERF_CTL");
    const char* ack_path = getenv("PERF_ACK");

    if (!ctl_path || !ack_path) {
        cerr << "Missing perf control paths.\n";
        return 1;
    }

    ofstream control(ctl_path);
    ifstream ack(ack_path);

    if (!control || !ack) {
        cerr << "Unable to open perf control pipes.\n";
        return 1;
    }

    // Enable counters after initialization and warm-up.
    perf_control(control, ack, "enable");

    const auto start = chrono::steady_clock::now();

    // Each load depends on the previous load, limiting
    // memory-level parallelism and exposing access latency.
    for (uint64_t step = 0; step < steps; ++step) {
        index = next[index];
    }

    const auto stop = chrono::steady_clock::now();

    // Exclude result processing from hardware counters.
    perf_control(control, ack, "disable");

    const auto elapsed_ns =
        chrono::duration_cast<chrono::nanoseconds>(
            stop - start
        ).count();

    const double latency =
        static_cast<double>(elapsed_ns) / steps;

    // Report the final index to prevent the compiler
    // from eliminating the pointer-chasing loop.
    cout << "Working-set bytes: " << bytes << '\n'
         << "Array elements: " << entries << '\n'
         << "Operations: " << steps << '\n'
         << "Time (ns): " << elapsed_ns << '\n'
         << "Time per step (ns): " << latency << '\n'
         << "Final index: " << index << '\n';

    return 0;
}
