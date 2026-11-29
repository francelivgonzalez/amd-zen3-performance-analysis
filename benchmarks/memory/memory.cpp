#include <algorithm>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <numeric>
#include <random>
#include <string_view>
#include <vector>

int main(int argc, char* argv[]) {
    const std::string_view mode = argc == 2 ? argv[1] : "";
    if (mode != "sequential" && mode != "random") {
        std::cerr << "Usage: " << argv[0] << " sequential|random\n";
        return 1;
    }

    constexpr std::size_t element_count = 1'000'000;
    std::vector<std::uint32_t> data(element_count);
    std::vector<std::uint32_t> indices(element_count);

    std::iota(data.begin(), data.end(), 1u);
    std::iota(indices.begin(), indices.end(), 0u);

    if (mode == "random") {
        std::mt19937 generator(42);
        std::shuffle(indices.begin(), indices.end(), generator);
    }

    std::uint64_t sum = 0;
    const auto start = std::chrono::steady_clock::now();

    for (const auto index : indices) {
        sum += data[index];
    }

    const auto end = std::chrono::steady_clock::now();
    const auto elapsed_ns =
        std::chrono::duration_cast<std::chrono::nanoseconds>(end - start).count();

    std::cout << "Access pattern: " << mode << '\n'
              << "Data bytes: " << data.size() * sizeof(data[0]) << '\n'
              << "Index bytes: " << indices.size() * sizeof(indices[0]) << '\n'
              << "Operations: " << indices.size() << '\n'
              << "Time (ns): " << elapsed_ns << '\n'
              << "Sum: " << sum << '\n';
}
