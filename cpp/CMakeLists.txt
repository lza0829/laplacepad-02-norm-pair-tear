cmake_minimum_required(VERSION 3.16)
project(laplacepad LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

option(LAPLACEPAD_ASAN "Build with AddressSanitizer" OFF)

add_library(laplacepad_core
  src/grid.cpp
  src/boundary.cpp
  src/relax.cpp
  src/residual.cpp
  src/reference.cpp
  src/casebook.cpp
  src/runner.cpp
)
target_include_directories(laplacepad_core PUBLIC include)
target_compile_options(laplacepad_core PRIVATE -Wall -Wextra -O1)

if(LAPLACEPAD_ASAN)
  target_compile_options(laplacepad_core PUBLIC -fsanitize=address -fno-omit-frame-pointer)
  target_link_options(laplacepad_core PUBLIC -fsanitize=address -fno-omit-frame-pointer)
endif()

add_executable(laplacepad_run apps/run_case.cpp)
target_link_libraries(laplacepad_run PRIVATE laplacepad_core)
if(LAPLACEPAD_ASAN)
  target_compile_definitions(laplacepad_run PRIVATE LAPLACEPAD_ASAN_BUILD=1)
endif()

enable_testing()
add_test(NAME smoke_harmonic COMMAND laplacepad_run --case harmonic_xy --format kv)
add_test(NAME smoke_poisson COMMAND laplacepad_run --case poisson_quad --format kv)
