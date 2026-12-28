// Test suite for the thread pool. Uses a tiny self-contained harness so the
// project has no external dependencies (no network needed to build).
#include <atomic>
#include <chrono>
#include <cstdio>
#include <functional>
#include <future>
#include <memory>
#include <numeric>
#include <set>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#include "threadpool/parallel.hpp"
#include "threadpool/thread_pool.hpp"
#include "threadpool/work_queue.hpp"

// ---- minimal test harness -------------------------------------------------
namespace {
struct TestCase {
    const char* name;
    void (*fn)();
};
std::vector<TestCase>& registry() {
    static std::vector<TestCase> r;
    return r;
}
struct Registrar {
    Registrar(const char* n, void (*f)()) { registry().push_back({n, f}); }
};
struct Failure {
    std::string msg;
};
}  // namespace

#define TEST(name)                                   \
    static void name();                              \
    static Registrar reg_##name(#name, &name);       \
    static void name()

#define CHECK(cond)                                                                    \
    do {                                                                               \
        if (!(cond))                                                                   \
            throw Failure{std::string(__FILE__) + ":" + std::to_string(__LINE__) + \
                          ": CHECK(" #cond ") failed"};                              \
    } while (0)

#define CHECK_THROWS_AS(expr, Ex)                                                      \
    do {                                                                               \
        bool caught = false;                                                           \
        try {                                                                          \
            (void)(expr);                                                              \
        } catch (const Ex&) {                                                          \
            caught = true;                                                             \
        }                                                                              \
        if (!caught)                                                                   \
            throw Failure{std::string(__FILE__) + ":" + std::to_string(__LINE__) + \
                          ": expected " #Ex " from " #expr};                         \
    } while (0)

using namespace std::chrono_literals;

// ---- WorkQueue --------------------------------------------------------------

TEST(queue_fifo_order) {
    tp::WorkQueue<int> q;
    for (int i = 0; i < 5; ++i) CHECK(q.push(i));
    for (int i = 0; i < 5; ++i) CHECK(*q.pop() == i);
    CHECK(!q.try_pop().has_value());
}

TEST(queue_close_drains_then_ends) {
    tp::WorkQueue<int> q;
    q.push(1);
    q.push(2);
    q.close();
    CHECK(!q.push(3));        // refused after close
    CHECK(*q.pop() == 1);     // but existing items still drain
    CHECK(*q.pop() == 2);
    CHECK(!q.pop().has_value());  // closed + empty -> end
}

TEST(queue_close_wakes_blocked_consumer) {
    tp::WorkQueue<int> q;
    std::atomic<bool> got_end{false};
    std::thread t([&] { got_end = !q.pop().has_value(); });
    std::this_thread::sleep_for(20ms);
    q.close();
    t.join();
    CHECK(got_end);
}

TEST(queue_mpmc_no_loss_no_dup) {
    tp::WorkQueue<int> q;
    constexpr int kProducers = 4, kPer = 5000;
    std::vector<std::thread> producers, consumers;
    std::mutex mu;
    std::multiset<int> seen;
    for (int p = 0; p < kProducers; ++p)
        producers.emplace_back([&, p] {
            for (int i = 0; i < kPer; ++i) q.push(p * kPer + i);
        });
    for (int c = 0; c < 3; ++c)
        consumers.emplace_back([&] {
            while (auto v = q.pop()) {
                std::lock_guard<std::mutex> l(mu);
                seen.insert(*v);
            }
        });
    for (auto& t : producers) t.join();
    q.close();
    for (auto& t : consumers) t.join();
    CHECK(seen.size() == static_cast<size_t>(kProducers * kPer));
    std::set<int> unique(seen.begin(), seen.end());
    CHECK(unique.size() == seen.size());
}

// ---- ThreadPool: basics -----------------------------------------------------

TEST(submit_returns_value) {
    tp::ThreadPool pool(2);
    auto f = pool.submit([](int a, int b) { return a + b; }, 2, 3);
    CHECK(f.get() == 5);
}

TEST(submit_void_task) {
    tp::ThreadPool pool(2);
    std::atomic<int> x{0};
    auto f = pool.submit([&] { x = 42; });
    f.get();
    CHECK(x == 42);
}

TEST(submit_move_only_argument) {
    tp::ThreadPool pool(1);
    auto p = std::make_unique<int>(7);
    auto f = pool.submit([](std::unique_ptr<int> v) { return *v * 6; }, std::move(p));
    CHECK(f.get() == 42);
}

TEST(arguments_are_copied_not_referenced) {
    tp::ThreadPool pool(1);
    std::string s = "hello";
    auto f = pool.submit([](std::string v) { return v.size(); }, s);
    s.clear();  // must not affect the task's own copy
    CHECK(f.get() == 5);
}

TEST(default_thread_count_is_positive) {
    tp::ThreadPool pool;
    CHECK(pool.size() >= 1);
}

TEST(many_tasks_all_run) {
    tp::ThreadPool pool(4);
    std::vector<std::future<int>> futs;
    for (int i = 0; i < 1000; ++i) futs.push_back(pool.submit([i] { return i * i; }));
    long long sum = 0;
    for (auto& f : futs) sum += f.get();
    long long expected = 0;
    for (long long i = 0; i < 1000; ++i) expected += i * i;
    CHECK(sum == expected);
}

TEST(tasks_run_concurrently) {
    // With 4 workers, 4 tasks that each wait at a barrier-like counter can
    // only complete if they truly run at the same time.
    tp::ThreadPool pool(4);
    std::atomic<int> arrived{0};
    std::vector<std::future<bool>> futs;
    for (int i = 0; i < 4; ++i)
        futs.push_back(pool.submit([&] {
            ++arrived;
            auto deadline = std::chrono::steady_clock::now() + 2s;
            while (arrived < 4 && std::chrono::steady_clock::now() < deadline)
                std::this_thread::yield();
            return arrived.load() == 4;
        }));
    for (auto& f : futs) CHECK(f.get());
}

TEST(uses_multiple_threads) {
    tp::ThreadPool pool(4);
    std::mutex mu;
    std::set<std::thread::id> ids;
    std::vector<std::future<void>> futs;
    for (int i = 0; i < 64; ++i)
        futs.push_back(pool.submit([&] {
            std::this_thread::sleep_for(1ms);
            std::lock_guard<std::mutex> l(mu);
            ids.insert(std::this_thread::get_id());
        }));
    for (auto& f : futs) f.get();
    CHECK(ids.size() > 1);
    CHECK(ids.count(std::this_thread::get_id()) == 0);  // never on caller
}

// ---- Exceptions -------------------------------------------------------------

TEST(exception_propagates_through_future) {
    tp::ThreadPool pool(2);
    auto f = pool.submit([]() -> int { throw std::runtime_error("boom"); });
    CHECK_THROWS_AS(f.get(), std::runtime_error);
}

TEST(worker_survives_throwing_task) {
    tp::ThreadPool pool(1);  // a single worker: if it died, the next task hangs
    auto bad = pool.submit([] { throw std::logic_error("x"); });
    auto good = pool.submit([] { return 1; });
    CHECK_THROWS_AS(bad.get(), std::logic_error);
    CHECK(good.wait_for(2s) == std::future_status::ready);
    CHECK(good.get() == 1);
}

TEST(post_swallows_exceptions) {
    tp::ThreadPool pool(1);
    pool.post([] { throw 5; });
    auto f = pool.submit([] { return 9; });
    CHECK(f.get() == 9);
}

// ---- wait_idle & stats --------------------------------------------------------

TEST(wait_idle_waits_for_everything) {
    tp::ThreadPool pool(3);
    std::atomic<int> done{0};
    for (int i = 0; i < 50; ++i)
        pool.post([&] {
            std::this_thread::sleep_for(1ms);
            ++done;
        });
    pool.wait_idle();
    CHECK(done == 50);
    // Pool is still usable afterwards.
    CHECK(pool.submit([] { return 3; }).get() == 3);
}

TEST(wait_idle_on_empty_pool_returns) {
    tp::ThreadPool pool(2);
    pool.wait_idle();
    CHECK(pool.stats().completed == 0);
}

TEST(stats_counts_completed) {
    tp::ThreadPool pool(2);
    for (int i = 0; i < 10; ++i) pool.post([] {});
    pool.wait_idle();
    auto s = pool.stats();
    CHECK(s.threads == 2);
    CHECK(s.completed == 10);
    CHECK(s.queued == 0);
    CHECK(s.active == 0);
}

// ---- Shutdown -----------------------------------------------------------------

TEST(graceful_shutdown_runs_queued_tasks) {
    std::atomic<int> done{0};
    tp::ThreadPool pool(1);
    std::promise<void> gate;
    auto gate_f = gate.get_future().share();
    pool.post([gate_f] { gate_f.wait(); });  // hold the only worker
    for (int i = 0; i < 20; ++i) pool.post([&] { ++done; });
    std::thread opener([&] {
        std::this_thread::sleep_for(20ms);
        gate.set_value();
    });
    pool.shutdown();  // must wait for all 20 queued tasks
    opener.join();
    CHECK(done == 20);
    CHECK(pool.is_shut_down());
}

TEST(submit_after_shutdown_throws) {
    tp::ThreadPool pool(2);
    pool.shutdown();
    CHECK_THROWS_AS(pool.submit([] { return 1; }), tp::PoolStoppedError);
}

TEST(shutdown_is_idempotent) {
    tp::ThreadPool pool(2);
    pool.shutdown();
    pool.shutdown();
    CHECK(pool.shutdown_now() == 0);
}

TEST(shutdown_now_discards_pending) {
    tp::ThreadPool pool(1);
    std::promise<void> gate;
    auto gate_f = gate.get_future().share();
    std::promise<void> started;
    auto blocker = pool.submit([gate_f, &started] {
        started.set_value();
        gate_f.wait();
        return 1;
    });
    started.get_future().wait();  // worker is now busy
    std::atomic<int> ran{0};
    std::vector<std::future<void>> pending;
    for (int i = 0; i < 10; ++i) pending.push_back(pool.submit([&] { ++ran; }));

    std::thread opener([&] {
        std::this_thread::sleep_for(20ms);
        gate.set_value();
    });
    std::size_t dropped = pool.shutdown_now();
    opener.join();

    CHECK(dropped == 10);
    CHECK(ran == 0);
    CHECK(blocker.get() == 1);  // the running task was allowed to finish
    for (auto& f : pending) {
        bool broken = false;
        try {
            f.get();
        } catch (const std::future_error& e) {
            broken = (e.code() == std::future_errc::broken_promise);
        }
        CHECK(broken);
    }
}

TEST(destructor_drains_queue) {
    std::atomic<int> done{0};
    {
        tp::ThreadPool pool(2);
        for (int i = 0; i < 100; ++i) pool.post([&] { ++done; });
    }  // ~ThreadPool -> graceful shutdown
    CHECK(done == 100);
}

TEST(concurrent_submitters) {
    tp::ThreadPool pool(4);
    std::atomic<int> total{0};
    std::vector<std::thread> submitters;
    for (int s = 0; s < 4; ++s)
        submitters.emplace_back([&] {
            for (int i = 0; i < 500; ++i) pool.post([&] { ++total; });
        });
    for (auto& t : submitters) t.join();
    pool.wait_idle();
    CHECK(total == 2000);
}

TEST(shutdown_racing_submitters_is_consistent) {
    // Every submit() either succeeds (and its task runs) or throws.
    for (int round = 0; round < 20; ++round) {
        tp::ThreadPool pool(2);
        std::atomic<int> accepted{0}, ran{0};
        std::thread submitter([&] {
            for (int i = 0; i < 1000; ++i) {
                try {
                    pool.post([&] { ++ran; });
                    ++accepted;
                } catch (const tp::PoolStoppedError&) {
                    break;
                }
            }
        });
        std::this_thread::sleep_for(std::chrono::microseconds(50 * round));
        pool.shutdown();
        submitter.join();
        CHECK(ran == accepted);
    }
}

// ---- parallel helpers -----------------------------------------------------------

TEST(parallel_for_visits_each_index_once) {
    tp::ThreadPool pool(4);
    std::vector<std::atomic<int>> hits(10007);
    tp::parallel_for(pool, 0, hits.size(), [&](std::size_t i) { ++hits[i]; });
    for (auto& h : hits) CHECK(h == 1);
}

TEST(parallel_for_empty_range) {
    tp::ThreadPool pool(2);
    int calls = 0;
    tp::parallel_for(pool, 5, 5, [&](std::size_t) { ++calls; });
    CHECK(calls == 0);
}

TEST(parallel_for_rethrows) {
    tp::ThreadPool pool(2);
    CHECK_THROWS_AS(tp::parallel_for(pool, 0, 100,
                                     [](std::size_t i) {
                                         if (i == 50) throw std::out_of_range("50");
                                     }),
                    std::out_of_range);
}

TEST(parallel_reduce_sum) {
    tp::ThreadPool pool(4);
    auto sum = tp::parallel_reduce(
        pool, 1, 100001, 0LL, [](std::size_t i) { return static_cast<long long>(i); },
        [](long long a, long long b) { return a + b; });
    CHECK(sum == 5000050000LL);
}

// ---- runner -----------------------------------------------------------------------

int main() {
    int failed = 0;
    for (const auto& t : registry()) {
        try {
            t.fn();
            std::printf("  PASS  %s\n", t.name);
        } catch (const Failure& f) {
            ++failed;
            std::printf("  FAIL  %s\n        %s\n", t.name, f.msg.c_str());
        } catch (const std::exception& e) {
            ++failed;
            std::printf("  FAIL  %s\n        unexpected exception: %s\n", t.name, e.what());
        }
    }
    std::printf("\n%zu tests, %d failed\n", registry().size(), failed);
    return failed == 0 ? 0 : 1;
}
