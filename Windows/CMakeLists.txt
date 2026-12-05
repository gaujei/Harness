cmake_minimum_required(VERSION 3.25)
project(harness2_windows CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

option(HARNESS2_ASAN "Build with AddressSanitizer (MSVC /fsanitize=address)" OFF)

if(MSVC)
  add_compile_options(/W4 /WX)
  if(HARNESS2_ASAN)
    # /RTC1 conflicts with /fsanitize=address, so drop it from the Debug flags.
    string(REPLACE "/RTC1" "" CMAKE_CXX_FLAGS_DEBUG "${CMAKE_CXX_FLAGS_DEBUG}")
    string(REPLACE "/RTC1" "" CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS}")
    add_compile_options(/fsanitize=address)
    add_link_options(/fsanitize=address)
  endif()
endif()

enable_testing()

add_library(harness2_platform STATIC
  src/platform/platform.cpp
)
target_include_directories(harness2_platform PUBLIC
  ${CMAKE_CURRENT_SOURCE_DIR}/include
)

add_subdirectory(tests)
