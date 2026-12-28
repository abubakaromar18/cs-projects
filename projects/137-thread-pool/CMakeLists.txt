cmake_minimum_required(VERSION 3.14)
project(threadpool LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Threads REQUIRED)

# Header-only library target.
add_library(threadpool INTERFACE)
target_include_directories(threadpool INTERFACE include)
target_link_libraries(threadpool INTERFACE Threads::Threads)

add_executable(test_thread_pool tests/test_thread_pool.cpp)
target_link_libraries(test_thread_pool PRIVATE threadpool)
target_compile_options(test_thread_pool PRIVATE -Wall -Wextra -Wpedantic)

add_executable(primes examples/primes.cpp)
target_link_libraries(primes PRIVATE threadpool)

enable_testing()
add_test(NAME thread_pool_tests COMMAND test_thread_pool)
