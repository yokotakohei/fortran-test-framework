cmake_minimum_required(VERSION 3.18)
project(fortest_example LANGUAGES Fortran)

# Download the assertions and the runner of fortest.
include(FetchContent)
FetchContent_Declare(
    fortest-assertions
    GIT_REPOSITORY https://github.com/yokotakohei/fortran-test-framework.git
    GIT_TAG v0.3.0
    SOURCE_SUBDIR fortran
)
FetchContent_MakeAvailable(fortest-assertions)

# Library to test. Other targets find its module files in the directory "mod".
add_library(sample src/module_sample.f90)
set_target_properties(sample PROPERTIES Fortran_MODULE_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/mod)
target_include_directories(sample PUBLIC ${CMAKE_CURRENT_BINARY_DIR}/mod)

# Main program of the tests. fortest_main.f90 is written by "fortest generate test/".
enable_testing()
add_executable(fortest_main
    test/test_module_sample.f90
    test/fortest_main.f90
)
target_link_libraries(fortest_main PRIVATE sample fortest::assertions)
add_test(NAME fortest_main COMMAND fortest_main)
