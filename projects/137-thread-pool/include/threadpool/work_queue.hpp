// work_queue.hpp — a closable, blocking, multi-producer/multi-consumer queue.
//
// This is the synchronisation core of the thread pool. Producers push items,
// consumers block in pop() until either an item arrives or the queue is
// closed. Closing is a one-way transition: after close(), push() is refused,
// but consumers keep draining whatever is still queued. pop() only reports
// "finished" (std::nullopt) once the queue is both closed AND empty, which is
// exactly the condition a worker thread needs to exit gracefully.
#pragma once

#include <condition_variable>
#include <cstddef>
#include <deque>
#include <mutex>
#include <optional>
#include <utility>

namespace tp {

template <typename T>
class WorkQueue {
public:
    WorkQueue() = default;
    WorkQueue(const WorkQueue&) = delete;
    WorkQueue& operator=(const WorkQueue&) = delete;

    // Enqueue an item. Returns false (and leaves `item` untouched by value
    // semantics) if the queue has been closed.
    bool push(T item) {
        {
            std::lock_guard<std::mutex> lock(mu_);
            if (closed_) return false;
            items_.push_back(std::move(item));
        }
        // Notify outside the lock so the woken thread doesn't immediately
        // block on a mutex we still hold.
        not_empty_.notify_one();
        return true;
    }

    // Block until an item is available or the queue is closed and drained.
    std::optional<T> pop() {
        std::unique_lock<std::mutex> lock(mu_);
        // The predicate form guards against spurious wake-ups.
        not_empty_.wait(lock, [this] { return closed_ || !items_.empty(); });
        if (items_.empty()) return std::nullopt;  // closed and drained
        T item = std::move(items_.front());
        items_.pop_front();
        return item;
    }

    // Non-blocking variant.
    std::optional<T> try_pop() {
        std::lock_guard<std::mutex> lock(mu_);
        if (items_.empty()) return std::nullopt;
        T item = std::move(items_.front());
        items_.pop_front();
        return item;
    }

    // Refuse further pushes and wake every blocked consumer.
    void close() {
        {
            std::lock_guard<std::mutex> lock(mu_);
            closed_ = true;
        }
        not_empty_.notify_all();
    }

    // Remove and return everything still queued (used by shutdown_now()).
    std::deque<T> drain() {
        std::lock_guard<std::mutex> lock(mu_);
        std::deque<T> out;
        out.swap(items_);
        return out;
    }

    bool closed() const {
        std::lock_guard<std::mutex> lock(mu_);
        return closed_;
    }

    std::size_t size() const {
        std::lock_guard<std::mutex> lock(mu_);
        return items_.size();
    }

private:
    mutable std::mutex mu_;
    std::condition_variable not_empty_;
    std::deque<T> items_;
    bool closed_ = false;
};

}  // namespace tp
