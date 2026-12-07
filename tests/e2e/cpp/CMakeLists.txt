# Generated C++ code (tests/e2e/out/cpp) with the Fory runtime, plus the roundtrip runner.
cmake_minimum_required(VERSION 3.18)
project(e2e LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_BUILD_TYPE Debug)
set(CMAKE_CXX_FLAGS_DEBUG "-O0") # no debug info: half the compiler memory

# Fory has no binary C++ package. Same release as the fory-compiler pin.
include(FetchContent)
set(FORY_BUILD_SHARED OFF)
FetchContent_Declare(
  fory
  GIT_REPOSITORY https://github.com/apache/fory.git
  GIT_TAG v1.7.8
  GIT_SHALLOW ON
  SOURCE_SUBDIR cpp
)
FetchContent_MakeAvailable(fory)

add_executable(e2e runner.cc)
target_include_directories(e2e PRIVATE ../out/cpp)
target_link_libraries(e2e PRIVATE fory::serialization)
set_target_properties(e2e PROPERTIES RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR})
