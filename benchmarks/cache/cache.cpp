
#include <algorithm>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <numeric>
#include <random>
#include <string_view>
#include <vector>

using namespace std;

int main(int argc, char* argv[]) {

    // Check that the user provides a working-set size in bytes.
    if (argc != 2) {
        cerr << "Usage: " << argv[0] << " working_set_bytes\n";
        return 1;
    }

    // Convert the command-line argument into an integer.
    const string_view argument(argv[1]);
    const char* const end = argument.data() + argument.size();
    uint32_t bytes = 0;
    const auto parsed = from_chars(argument.data(), end, bytes);

    // Validate the input since each uint32_t occupies 4 bytes.
    if (parsed.ec != errc{} || parsed.ptr != end ||
        bytes < sizeof(uint32_t) || bytes % sizeof(uint32_t) != 0) {
        cerr << "Working-set bytes must be a positive multiple of 4.\n";
        return 1;
    }

    // Calculate the number of elements in the working set.
    const auto entries = bytes / sizeof(uint32_t);

    // Allocate the array used for pointer chasing.
    vector<uint32_t> next(entries);

    {
        // Create a temporary array to store the traversal order.
        vector<uint32_t> order(entries);

        // Fill the array with sequential indices: 0, 1, 2, ...
        iota(order.begin(), order.end(), 0u);

        // Use a fixed random seed for reproducible results.
        mt19937 generator(42);

        // Shuffle the indices to create an unpredictable access pattern.
        shuffle(order.begin(), order.end(), generator);

        // Connect each index to the next shuffled index.
        for (size_t i = 1; i < order.size(); ++i) {
            next[order[i - 1]] = order[i];
        }

        // Connect the last index to the first to create a closed cycle.
        next[order.back()] = order.front();

        // The temporary order array is released at the end of this scope.
    }

    // Keep the number of memory accesses constant for every working-set size.
    constexpr uint64_t steps = 10'000'000;

    // Start pointer chasing at index zero.
    uint32_t index = 0;

    // Start the timer after all initialization is complete.
    const auto start = chrono::steady_clock::now();

    // Perform 10 million dependent memory loads.
    // Each memory access determines the location of the next access.
    // This limits overlapping loads and helps measure memory latency.
    for (uint64_t step = 0; step < steps; ++step) {
        index = next[index];
    }

    // Stop the timer after completing all memory accesses.
    const auto stop = chrono::steady_clock::now();

    // Convert the total execution time into nanoseconds.
    const auto elapsed_ns =
        chrono::duration_cast<chrono::nanoseconds>(stop - start).count();

    // Display the benchmark results.
    // Divide total execution time by the number of operations
    // to calculate the average latency per dependent load.
    // Output the final index to help prevent compiler optimization
    // from removing the benchmark loop.
    cout << "Working-set bytes: " << bytes << '\n'
         << "Operations: " << steps << '\n'
         << "Time (ns): " << elapsed_ns << '\n'
         << "Time per step (ns): " << static_cast<double>(elapsed_ns) / steps << '\n'
         << "Final index: " << index << '\n';
}
