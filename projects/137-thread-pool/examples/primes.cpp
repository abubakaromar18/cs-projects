// primes.cpp — count primes below N serially and with the thread pool,
// and report the speed-up. Demonstrates submit()/futures and parallel_reduce.
//
//   ./build/primes [N] [threads]
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <future>
#include <vector>

#include "threadpool/parallel.hpp"
#include "threadpool/thread_pool.hpp"

namespace {

bool is_prime(std::size_t n) {
    if (n < 2) return false;
    if (n % 2 == 0) return n == 2;
    for (std::size_t d = 3; d * d <= n; d += 2)
        if (n % d == 0) return false;
    return true;
}

template <typename F>
double time_ms(F&& f) {
    auto t0 = std::chrono::steady_clock::now();
    f();
    auto t1 = std::chrono::steady_clock::now();
    return std::chrono::duration<double, std::milli>(t1 - t0).count();
}

}  // namespace

int main(int argc, char** argv) {
    const std::size_t n = argc > 1 ? std::strtoull(argv[1], nullptr, 10) : 5'000'000;
    const std::size_t threads = argc > 2 ? std::strtoull(argv[2], nullptr, 10) : 0;

    std::size_t serial = 0;
    double serial_ms = time_ms([&] {
        for (std::size_t i = 0; i < n; ++i) serial += is_prime(i);
    });

    tp::ThreadPool pool(threads);
    std::size_t parallel = 0;
    double parallel_ms = time_ms([&] {
        parallel = tp::parallel_reduce(
            pool, 0, n, std::size_t{0}, [](std::size_t i) -> std::size_t { return is_prime(i); },
            [](std::size_t a, std::size_t b) { return a + b; });
    });

    // The same thing by hand with explicit futures, one per block.
    std::size_t by_hand = 0;
    double futures_ms = time_ms([&] {
        const std::size_t block = 100'000;
        std::vector<std::future<std::size_t>> futs;
        for (std::size_t lo = 0; lo < n; lo += block)
            futs.push_back(pool.submit([lo, hi = std::min(n, lo + block)] {
                std::size_t c = 0;
                for (std::size_t i = lo; i < hi; ++i) c += is_prime(i);
                return c;
            }));
        for (auto& f : futs) by_hand += f.get();
    });

    std::printf("primes below %zu\n", n);
    std::printf("  serial          : %zu  (%.1f ms)\n", serial, serial_ms);
    std::printf("  parallel_reduce : %zu  (%.1f ms, %zu threads, %.2fx)\n", parallel,
                parallel_ms, pool.size(), serial_ms / parallel_ms);
    std::printf("  submit+futures  : %zu  (%.1f ms, %.2fx)\n", by_hand, futures_ms,
                serial_ms / futures_ms);
    auto s = pool.stats();
    std::printf("  pool stats      : %zu tasks completed\n", s.completed);
    return (serial == parallel && serial == by_hand) ? 0 : 1;
}
