// parallel.hpp — data-parallel helpers built on top of ThreadPool.
//
// parallel_for splits [begin, end) into contiguous chunks, submits one task
// per chunk and waits on all futures. parallel_reduce does the same but
// combines per-chunk partial results — a classic map/reduce shape that
// avoids sharing a single accumulator (and thus avoids contention).
#pragma once

#include <algorithm>
#include <cstddef>
#include <future>
#include <vector>

#include "thread_pool.hpp"

namespace tp {

namespace detail {
// Choose a chunk count: a few chunks per worker smooths out imbalance
// between chunks without drowning the queue in tiny tasks.
inline std::size_t chunk_count(const ThreadPool& pool, std::size_t n) {
    std::size_t c = pool.size() * 4;
    return std::max<std::size_t>(1, std::min(c, n));
}
}  // namespace detail

// Call body(i) for every i in [begin, end). Rethrows the first exception
// (in chunk order) after all chunks have finished.
template <typename Body>
void parallel_for(ThreadPool& pool, std::size_t begin, std::size_t end, Body body) {
    if (begin >= end) return;
    const std::size_t n = end - begin;
    const std::size_t chunks = detail::chunk_count(pool, n);
    const std::size_t step = (n + chunks - 1) / chunks;

    std::vector<std::future<void>> futs;
    futs.reserve(chunks);
    for (std::size_t lo = begin; lo < end; lo += step) {
        const std::size_t hi = std::min(end, lo + step);
        futs.push_back(pool.submit([lo, hi, &body] {
            for (std::size_t i = lo; i < hi; ++i) body(i);
        }));
    }
    // Wait for everything first so no task outlives `body`, then surface
    // the first error.
    for (auto& f : futs) f.wait();
    for (auto& f : futs) f.get();
}

// Reduce map(i) over [begin, end) with an associative `combine`.
template <typename T, typename Map, typename Combine>
T parallel_reduce(ThreadPool& pool, std::size_t begin, std::size_t end, T identity, Map map,
                  Combine combine) {
    if (begin >= end) return identity;
    const std::size_t n = end - begin;
    const std::size_t chunks = detail::chunk_count(pool, n);
    const std::size_t step = (n + chunks - 1) / chunks;

    std::vector<std::future<T>> futs;
    for (std::size_t lo = begin; lo < end; lo += step) {
        const std::size_t hi = std::min(end, lo + step);
        futs.push_back(pool.submit([lo, hi, identity, &map, &combine] {
            T acc = identity;
            for (std::size_t i = lo; i < hi; ++i) acc = combine(acc, map(i));
            return acc;
        }));
    }
    for (auto& f : futs) f.wait();
    T total = identity;
    for (auto& f : futs) total = combine(total, f.get());  // chunk order: deterministic
    return total;
}

}  // namespace tp
