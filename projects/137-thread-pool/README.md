# Thread Pool (C++)

A header-only, fixed-size thread pool in C++17. You submit any callable with arguments and get back a `std::future` for its result. Exceptions are carried back through the future, the pool can wait until it is idle, and it has two shutdown modes: a graceful one that drains the queue and an abrupt one that discards it. Two helpers built on the pool, `parallel_for` and `parallel_reduce`, cover common data-parallel loops.

```cpp
#include "threadpool/thread_pool.hpp"

tp::ThreadPool pool(4);                       // 0 / default = hardware_concurrency()
auto f = pool.submit([](int a, int b) { return a + b; }, 2, 3);
int five = f.get();                           // blocks until the task ran

pool.post([] { /* fire and forget */ });
pool.wait_idle();                             // everything submitted so far is done
pool.shutdown();                              // graceful; also done by the destructor
```

## Key CS concepts

| Concept | Where |
|---|---|
| **Producer/consumer with a monitor**: a mutex plus a condition variable, waiting with a predicate so spurious wake-ups are harmless | `WorkQueue::pop` |
| **Closable queue**: `close()` is a one-way state change. `pop()` reports "done" only when the queue is closed *and* empty, which is the worker's exit condition for a graceful drain | `work_queue.hpp` |
| **Futures and promises**: `std::packaged_task` connects a task to its `std::future`. Return values *and* exceptions cross threads safely | `ThreadPool::submit` |
| **Type erasure**: tasks with any signature are stored as `std::function<void()>`. The move-only `packaged_task` is wrapped in a `shared_ptr` so it can be copied | `submit` |
| **Decay-copy argument binding** (like `std::thread`): arguments are owned by the task, so the caller's variables can change or die after `submit()` returns. Move-only arguments work | `submit` |
| **Graceful vs. abrupt shutdown**: `shutdown()` runs everything queued. `shutdown_now()` drains the queue and destroys the tasks, which makes their futures report `broken_promise` | `shutdown`, `shutdown_now` |
| **RAII**: the destructor shuts down and joins, so threads are never leaked or detached | `~ThreadPool` |
| **Quiescence detection**: a `pending` counter (queued + running) is incremented *before* the push, so `wait_idle()` can never see a false "idle" | `wait_idle`, `finish_one` |
| **Fault isolation**: a task that throws never kills its worker | `worker_loop` |
| **Chunked data parallelism / map-reduce**: about 4 chunks per worker balance the load, and per-chunk accumulators avoid contention on one shared total | `parallel.hpp` |
| **Race detection**: the full suite runs clean under ThreadSanitizer and ASan+UBSan | `make tsan`, `make asan` |

## Layout

```
include/threadpool/work_queue.hpp   closable blocking MPMC queue
include/threadpool/thread_pool.hpp  ThreadPool, PoolStats, PoolStoppedError
include/threadpool/parallel.hpp     parallel_for, parallel_reduce
tests/test_thread_pool.cpp          29 tests, self-contained harness (no deps)
examples/primes.cpp                 serial vs. pooled prime counting
Makefile, CMakeLists.txt
```

## Build, test, run

Requirements: a C++17 compiler (g++ ≥ 9 or clang ≥ 10) and `make`. CMake is optional.

```sh
make test        # build and run the test suite
make tsan        # tests under ThreadSanitizer
make asan        # tests under AddressSanitizer + UBSan
make demo        # prime-counting benchmark
./build/primes 10000000 8   # N, thread count

# or with CMake
cmake -S . -B build && cmake --build build && (cd build && ctest)
```

The library is header-only. To use it elsewhere, add `include/` to your include path and link with `-pthread`.

## Example output

```
$ make test
  PASS  queue_fifo_order
  PASS  queue_close_drains_then_ends
  ...
  PASS  shutdown_now_discards_pending
  PASS  destructor_drains_queue
  PASS  shutdown_racing_submitters_is_consistent
  PASS  parallel_reduce_sum

29 tests, 0 failed

$ ./build/primes 2000000          # 2-core machine
primes below 2000000
  serial          : 148933  (238.4 ms)
  parallel_reduce : 148933  (133.1 ms, 2 threads, 1.79x)
  submit+futures  : 148933  (122.3 ms, 1.95x)
  pool stats      : 28 tasks completed
```

## API summary

| Member | Behaviour |
|---|---|
| `ThreadPool(n = 0)` | Spawns `n` workers (0 means `hardware_concurrency()`) |
| `submit(f, args...)` | Returns `std::future<R>`. Throws `PoolStoppedError` after shutdown |
| `post(f)` | Fire and forget. Exceptions are captured and discarded |
| `wait_idle()` | Blocks until no task is queued or running. The pool stays usable |
| `shutdown()` | Graceful and idempotent: refuses new work, finishes the queue, joins |
| `shutdown_now()` | Discards queued tasks (returns how many), lets running ones finish, joins |
| `stats()` | `{threads, queued, active, completed}` snapshot |

Calling `shutdown()` from inside a task would make a worker try to join itself. The pool detects this and throws `std::logic_error`.

## Possible extensions

- **Work stealing**: one deque per worker, with idle workers stealing from the back of busy ones (Chase–Lev deque) to reduce contention on the shared queue.
- **Priorities**: swap the deque for a `std::priority_queue` keyed on a priority given at submit time.
- **Dynamic sizing**: grow the pool under backlog and shrink idle workers after a timeout.
- **Bounded queue with back-pressure**: block or reject in `submit()` when the queue is full.
- **Cancellation tokens** (`std::stop_token` in C++20) and **delayed or periodic tasks** run by a timer thread.
- **Continuations**: `then()` chaining, for example by returning a richer future type.
