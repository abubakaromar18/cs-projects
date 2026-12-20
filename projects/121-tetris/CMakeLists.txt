cmake_minimum_required(VERSION 3.16)
project(tetris VERSION 1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

option(TETRIS_BUILD_GAME "Build the SFML game executable" ON)
option(TETRIS_BUILD_TESTS "Build the unit tests" ON)

if(MSVC)
  set(TETRIS_WARNINGS /W4)
else()
  set(TETRIS_WARNINGS -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wno-sign-conversion)
endif()

# --- Core rules library: pure C++17, no SFML -------------------------------
add_library(tetris_core
  src/board.cpp
  src/game.cpp
  src/piece.cpp
  src/pixel_font.cpp
  src/randomizer.cpp
  src/scoring.cpp
  src/srs.cpp)
target_include_directories(tetris_core PUBLIC include)
target_compile_options(tetris_core PRIVATE ${TETRIS_WARNINGS})

# --- SFML frontend ----------------------------------------------------------
if(TETRIS_BUILD_GAME)
  find_package(SFML 2.5 COMPONENTS graphics window system)
  if(SFML_FOUND)
    add_executable(tetris app/main.cpp app/renderer.cpp)
    target_link_libraries(tetris PRIVATE tetris_core sfml-graphics sfml-window sfml-system)
    # Pixel math mixes int and float freely, so skip -Wconversion here.
    if(MSVC)
      target_compile_options(tetris PRIVATE /W4)
    else()
      target_compile_options(tetris PRIVATE -Wall -Wextra -Wpedantic -Wshadow)
    endif()
  else()
    message(WARNING "SFML 2.5+ not found: building only the core library and tests. "
                    "Install SFML (e.g. libsfml-dev) to build the game.")
  endif()
endif()

# --- Tests ------------------------------------------------------------------
if(TETRIS_BUILD_TESTS)
  enable_testing()
  add_executable(tetris_tests
    tests/test_main.cpp
    tests/test_pieces_board.cpp
    tests/test_rules.cpp
    tests/test_game.cpp)
  target_link_libraries(tetris_tests PRIVATE tetris_core)
  target_compile_options(tetris_tests PRIVATE ${TETRIS_WARNINGS})
  add_test(NAME tetris_tests COMMAND tetris_tests)
endif()
