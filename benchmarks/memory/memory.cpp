
#include <algorithm>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <numeric>
#include <random>
#include <string_view>
#include <vector>

using namespace std;

int main(int argc, char* argv[]) {

    // Read the requested memory access pattern.
    const string_view mode = argc == 2 ? argv[1] : "";

    // Make sure the user selects sequential or random access.
    if (mode != "sequential" && mode != "random") {
        cerr << "Usage: " << argv[0] << " sequential|random\n";
        return 1;
    }

    // Keep the number of elements constant for both access patterns.
    constexpr size_t element_count = 1'000'000;

    // Allocate the array containing the actual data.
    vector<uint32_t> data(element_count);

    // Allocate the array that determines the memory access order.
    vector<uint32_t> indices(element_count);

    // Fill the data array with values from 1 to 1,000,000.
    iota(data.begin(), data.end(), 1u);

    // Fill the indices array with values from 0 to 999,999.
    iota(indices.begin(), indices.end(), 0u);

    // Only shuffle the indices when testing random access.
    if (mode == "random") {

        // Use a fixed random seed for reproducibility.
        mt19937 generator(42);

        // Randomize the access order without changing the actual data.
        shuffle(indices.begin(), indices.end(), generator);
    }

    // Store the sum of all accessed data values.
    // Use a 64-bit integer to prevent integer overflow.
    uint64_t sum = 0;

    // Start timing after allocation, initialization, and shuffling.
    // This ensures we only measure the traversal itself.
    const auto start = chrono::steady_clock::now();

    // Perform one million memory reads.
    // Both access patterns execute the exact same loop.
    // Only the order of the indices changes.
    for (const auto index : indices) {
        sum += data[index];
    }

    // Stop timing after all memory accesses are complete.
    const auto end = chrono::steady_clock::now();

    // Convert the total execution time into nanoseconds.
    const auto elapsed_ns =
        chrono::duration_cast<chrono::nanoseconds>(end - start).count();

    // Display the access pattern, array sizes, operation count,
    // total execution time, and checksum.
    // The checksum helps verify that both patterns process the same data
    // and prevents the compiler from simply discarding the result.
    cout << "Access pattern: " << mode << '\n'
         << "Data bytes: " << data.size() * sizeof(data[0]) << '\n'
         << "Index bytes: " << indices.size() * sizeof(indices[0]) << '\n'
         << "Operations: " << indices.size() << '\n'
         << "Time (ns): " << elapsed_ns << '\n'
         << "Sum: " << sum << '\n';
}
