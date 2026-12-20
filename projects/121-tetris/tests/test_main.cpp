#include <cstring>

#include "test_framework.hpp"

// Runs every registered test (or only those whose name contains argv[1]).
int main(int argc, char** argv) {
    const char* filter = argc > 1 ? argv[1] : nullptr;
    int run = 0;
    int failedTests = 0;
    for (const auto& test : testing::registry()) {
        if (filter && !std::strstr(test.name, filter)) continue;
        const int before = testing::failures();
        test.body();
        ++run;
        if (testing::failures() != before) {
            ++failedTests;
            std::cerr << "FAIL " << test.name << "\n";
        } else {
            std::cout << "ok   " << test.name << "\n";
        }
    }
    std::cout << "\n" << run - failedTests << "/" << run << " tests passed\n";
    return failedTests == 0 && run > 0 ? 0 : 1;
}
