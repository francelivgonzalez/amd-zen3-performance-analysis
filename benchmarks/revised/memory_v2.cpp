// Experiment B - Memory Access Patterns
// Contributor: Franceli Gonzalez
//
// Compares sequential and pseudorandom memory access
// using AMD Zen 3 hardware performance counters.

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <numeric>
#include <random>
#include <vector>
#include <string>
#include <fstream>
#include <cstdlib>
#include <stdexcept>

using namespace std;

// Send a command to perf and verify acknowledgment.
void perf_control(
    ofstream& control,
    ifstream& ack,
    const char* command
) {
    control << command << endl;

    string response;

    if (!getline(ack, response)) {
        throw runtime_error("Missing perf acknowledgment");
    }

    response.erase(
        remove(response.begin(), response.end(), '\0'),
        response.end()
    );

    if (response != "ack") {
        throw runtime_error("Invalid perf acknowledgment");
    }
}

int main(int argc, char* argv[]) {

    string mode = argc == 2 ? argv[1] : "";

    if (mode != "sequential" && mode != "random") {
        cerr << "Usage: sequential|random\n";
        return 1;
    }

    constexpr size_t element_count = 1'000'000;
    constexpr uint64_t repetitions = 100;

    vector<uint32_t> data(element_count);
    vector<uint32_t> indices(element_count);

    // Initialize identical arrays for both access patterns.
    iota(data.begin(), data.end(), 1u);
    iota(indices.begin(), indices.end(), 0u);

    // Shuffle only the access order.
    if (mode == "random") {
        mt19937 generator(42);
        shuffle(indices.begin(), indices.end(), generator);
    }

    // Warm up the data and index arrays.
    uint64_t warmup = 0;

    for (const auto index : indices) {
        warmup += data[index];
    }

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

    uint64_t sum = 0;

    // Exclude initialization and shuffling from counters.
    perf_control(control, ack, "enable");

    const auto start = chrono::steady_clock::now();

    for (uint64_t rep = 0; rep < repetitions; ++rep) {

        // Prevent the compiler from reusing previous results.
        asm volatile("" ::: "memory");

        for (const auto index : indices) {
            sum += data[index];
        }
    }

    const auto stop = chrono::steady_clock::now();

    perf_control(control, ack, "disable");

    const auto elapsed_ns =
        chrono::duration_cast<chrono::nanoseconds>(
            stop - start
        ).count();

    const uint64_t operations =
        element_count * repetitions;

    // Verify that both access patterns perform equal work.
    const uint64_t expected =
        uint64_t(element_count) *
        (element_count + 1) / 2;

    if (warmup != expected ||
        sum != expected * repetitions) {

        cerr << "Checksum mismatch\n";
        return 1;
    }

    cout << "Access pattern: " << mode << '\n'
         << "Data bytes: " << data.size() * sizeof(data[0]) << '\n'
         << "Index bytes: " << indices.size() * sizeof(indices[0]) << '\n'
         << "Repetitions: " << repetitions << '\n'
         << "Operations: " << operations << '\n'
         << "Time (ns): " << elapsed_ns << '\n'
         << "Time per access (ns): "
         << double(elapsed_ns) / operations << '\n'
         << "Warmup sum: " << warmup << '\n'
         << "Sum: " << sum << '\n';

    return 0;
}
