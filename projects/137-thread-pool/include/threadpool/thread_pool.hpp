// thread_pool.hpp — a fixed-size thread pool with futures and graceful shutdown.
//
// Usage:
//     tp::ThreadPool pool(4);
//     auto f = pool.submit([](int a, int b) { return a + b; }, 2, 3);
//     int five = f.get();
//
// Design notes
// ------------
// * Tasks are type-erased into `std::function<void()>`. Because a
//   `std::packaged_task` is move-only and std::function requires copyable
//   callables, each packaged_task is held by a shared_ptr.
// * Results and exceptions travel back to the caller through the
//   std::future returned by submit(). A throwing task never kills a worker.
// * Two shutdown modes:
//     shutdown()      graceful — stop accepting work, finish everything queued.
//     shutdown_now()  abrupt   — stop accepting work, discard queued tasks
//                                (their futures report std::broken_promise),
//                                let running tasks finish.
//   The destructor performs a graceful shutdown, so a pool never leaks or
//   detaches threads (RAII).
// * wait_idle() blocks until the queue is empty and no task is running,
//   without shutting the pool down.
#pragma once

#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <functional>
#include <future>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <thread>
#include <tuple>
#include <type_traits>
#include <utility>
#include <vector>

#include "work_queue.hpp"

namespace tp {

// Thrown by submit() once the pool has begun shutting down.
class PoolStoppedError : public std::runtime_error {
public:
    PoolStoppedError() : std::runtime_error("thread pool is shut down") {}
};

struct PoolStats {
    std::size_t threads;
    std::size_t queued;     // waiting in the queue
    std::size_t active;     // currently executing
    std::size_t completed;  // finished (successfully or by throwing)
};

class ThreadPool {
public:
    using Task = std::function<void()>;

    // Spawn `num_threads` workers. 0 means "one per hardware thread".
    explicit ThreadPool(std::size_t num_threads = 0) {
        if (num_threads == 0) {
            num_threads = std::thread::hardware_concurrency();
            if (num_threads == 0) num_threads = 1;  // value is only a hint
        }
        workers_.reserve(num_threads);
        try {
            for (std::size_t i = 0; i < num_threads; ++i)
                workers_.emplace_back([this] { worker_loop(); });
        } catch (...) {
            // Thread creation can fail; don't leave joinable threads behind.
            shutdown();
            throw;
        }
    }

    ThreadPool(const ThreadPool&) = delete;
    ThreadPool& operator=(const ThreadPool&) = delete;

    ~ThreadPool() { shutdown(); }

    // Submit a callable with arguments; returns a future for its result.
    template <typename F, typename... Args>
    auto submit(F&& f, Args&&... args)
        -> std::future<std::invoke_result_t<std::decay_t<F>, std::decay_t<Args>...>> {
        using R = std::invoke_result_t<std::decay_t<F>, std::decay_t<Args>...>;

        // Bind the arguments by value (decay-copy, like std::thread does) so
        // the task owns everything it needs after submit() returns.
        auto bound = [fn = std::forward<F>(f),
                      tup = std::make_tuple(std::forward<Args>(args)...)]() mutable -> R {
            return std::apply(std::move(fn), std::move(tup));
        };
        auto task = std::make_shared<std::packaged_task<R()>>(std::move(bound));
        std::future<R> fut = task->get_future();

        {
            // pending_ is incremented before the push so wait_idle() can never
            // observe "queue empty, nothing active" while a push is in flight.
            std::lock_guard<std::mutex> lock(idle_mu_);
            ++pending_;
        }
        if (!queue_.push([task] { (*task)(); })) {
            finish_one(/*ran=*/false);
            throw PoolStoppedError();
        }
        return fut;
    }

    // Fire-and-forget convenience. Exceptions are swallowed into the
    // (discarded) future, so they cannot terminate a worker.
    template <typename F>
    void post(F&& f) {
        (void)submit(std::forward<F>(f));
    }

    // Block until every submitted task has finished. The pool stays usable.
    void wait_idle() {
        std::unique_lock<std::mutex> lock(idle_mu_);
        idle_cv_.wait(lock, [this] { return pending_ == 0; });
    }

    // Graceful: refuse new work, run everything already queued, join workers.
    // Idempotent and safe to call from any non-worker thread.
    void shutdown() {
        queue_.close();
        join_all();
    }

    // Abrupt: refuse new work, drop queued tasks, wait for running ones.
    // Returns the number of tasks that were discarded. Their futures will
    // throw std::future_error(broken_promise) from get().
    std::size_t shutdown_now() {
        queue_.close();
        auto dropped = queue_.drain();
        const std::size_t n = dropped.size();
        dropped.clear();  // destroys the packaged_tasks -> broken promises
        for (std::size_t i = 0; i < n; ++i) finish_one(/*ran=*/false);
        join_all();
        return n;
    }

    bool is_shut_down() const { return queue_.closed(); }

    std::size_t size() const { return workers_.size(); }

    PoolStats stats() const {
        return PoolStats{workers_.size(), queue_.size(),
                         active_.load(std::memory_order_relaxed),
                         completed_.load(std::memory_order_relaxed)};
    }

private:
    void worker_loop() {
        // pop() returns nullopt only once the queue is closed and empty.
        while (auto task = queue_.pop()) {
            active_.fetch_add(1, std::memory_order_relaxed);
            // packaged_task captures exceptions into the future, but guard
            // anyway: a task posted as a raw std::function must not escape.
            try {
                (*task)();
            } catch (...) {
            }
            active_.fetch_sub(1, std::memory_order_relaxed);
            finish_one(/*ran=*/true);
        }
    }

    void finish_one(bool ran) {
        if (ran) completed_.fetch_add(1, std::memory_order_relaxed);
        bool now_idle;
        {
            std::lock_guard<std::mutex> lock(idle_mu_);
            now_idle = (--pending_ == 0);
        }
        if (now_idle) idle_cv_.notify_all();
    }

    void join_all() {
        std::lock_guard<std::mutex> lock(join_mu_);  // concurrent shutdowns
        for (auto& t : workers_) {
            if (t.joinable()) {
                if (t.get_id() == std::this_thread::get_id())
                    throw std::logic_error("shutdown() called from a worker thread");
                t.join();
            }
        }
    }

    WorkQueue<Task> queue_;
    std::vector<std::thread> workers_;
    std::mutex join_mu_;

    std::mutex idle_mu_;
    std::condition_variable idle_cv_;
    std::size_t pending_ = 0;  // queued + running, guarded by idle_mu_

    std::atomic<std::size_t> active_{0};
    std::atomic<std::size_t> completed_{0};
};

}  // namespace tp
