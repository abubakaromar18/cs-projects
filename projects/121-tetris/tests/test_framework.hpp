// A deliberately tiny unit-test harness (no external dependency):
//   TEST(name) { CHECK(cond); CHECK_EQ(a, b); }
// Tests self-register via static objects; test_main.cpp runs them all.
#pragma once

#include <functional>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

namespace testing {

struct TestCase {
    const char* name;
    std::function<void()> body;
};

inline std::vector<TestCase>& registry() {
    static std::vector<TestCase> tests;
    return tests;
}

inline int& failures() {
    static int count = 0;
    return count;
}

struct Registrar {
    Registrar(const char* name, std::function<void()> body) { registry().push_back({name, std::move(body)}); }
};

inline void reportFailure(const char* file, int line, const std::string& message) {
    ++failures();
    std::cerr << "  " << file << ":" << line << ": " << message << "\n";
}

}  // namespace testing

#define TEST_CONCAT_INNER(a, b) a##b
#define TEST_CONCAT(a, b) TEST_CONCAT_INNER(a, b)

#define TEST(name)                                                             \
    static void name();                                                        \
    static ::testing::Registrar TEST_CONCAT(registrar_, name)(#name, name);    \
    static void name()

#define CHECK(cond)                                                            \
    do {                                                                       \
        if (!(cond)) ::testing::reportFailure(__FILE__, __LINE__, "CHECK(" #cond ") failed"); \
    } while (0)

#define CHECK_EQ(actual, expected)                                             \
    do {                                                                       \
        const auto& a_ = (actual);                                             \
        const auto& e_ = (expected);                                           \
        if (!(a_ == e_)) {                                                     \
            std::ostringstream os_;                                            \
            os_ << "CHECK_EQ(" #actual ", " #expected ") failed: got " << +a_ \
                << ", expected " << +e_;                                       \
            ::testing::reportFailure(__FILE__, __LINE__, os_.str());           \
        }                                                                      \
    } while (0)

#define CHECK_NEAR(actual, expected, tol)                                      \
    do {                                                                       \
        const double a_ = (actual), e_ = (expected);                           \
        if (a_ - e_ > (tol) || e_ - a_ > (tol)) {                              \
            std::ostringstream os_;                                            \
            os_ << "CHECK_NEAR(" #actual ", " #expected ") failed: got " << a_ \
                << ", expected " << e_;                                        \
            ::testing::reportFailure(__FILE__, __LINE__, os_.str());           \
        }                                                                      \
    } while (0)
