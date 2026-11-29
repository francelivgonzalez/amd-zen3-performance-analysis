#include <algorithm>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <numeric>
#include <random>
#include <string_view>
#include <vector>

int main(int argc, char* argv[]) {
    if (argc != 2) {
        std::cerr << "Usage: " << argv[0] << " working_set_bytes\n";
        return 1;
    }

    const std::string_view argument(argv[1]);
    const char* const end = argument.data() + argument.size();
    std::uint32_t bytes = 0;
    const auto parsed = std::from_chars(argument.data(), end, bytes);

    if (parsed.ec != std::errc{} || parsed.ptr != end ||
        bytes < sizeof(std::uint32_t) || bytes % sizeof(std::uint32_t) != 0) {
        std::cerr << "Working-set bytes must be a positive multiple of 4.\n";
        return 1;
    }

    const auto entries = bytes / sizeof(std::uint32_t);
    std::vector<std::uint32_t> next(entries);
    {
        std::vector<std::uint32_t> order(entries);
        std::iota(order.begin(), order.end(), 0u);
        std::mt19937 generator(42);
        std::shuffle(order.begin(), order.end(), generator);

        for (std::size_t i = 1; i < order.size(); ++i) {
            next[order[i - 1]] = order[i];
        }
        next[order.back()] = order.front();
    }

    constexpr std::uint64_t steps = 10'000'000;
    std::uint32_t index = 0;
    const auto start = std::chrono::steady_clock::now();

    for (std::uint64_t step = 0; step < steps; ++step) {
        index = next[index];
    }

    const auto stop = std::chrono::steady_clock::now();
    const auto elapsed_ns =
        std::chrono::duration_cast<std::chrono::nanoseconds>(stop - start).count();

    std::cout << "Working-set bytes: " << bytes << '\n'
              << "Operations: " << steps << '\n'
              << "Time (ns): " << elapsed_ns << '\n'
              << "Time per step (ns): " << static_cast<double>(elapsed_ns) / steps << '\n'
              << "Final index: " << index << '\n';
}
