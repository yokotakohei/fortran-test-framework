# fortest - Testing Framework for Fortran

A testing framework for Fortran with automated test discovery and execution, powered by Python.


## Features

- Assertion functions for integers, reals, doubles, logicals, strings, and arrays
- Automatic detection and handling of error stop in tests
- Automatic test discovery for files matching `test_*.f90` and `module_test_*.f90`
- One generated main program for all tests, which can be built and run without Python
- Every test is judged separately, also after an abnormal termination of another one
- Integration with FPM and CMake


## Architecture

fortest consists of two components:

1. **Python command** (installed via pip): Finds the tests, generates the main program, and calls the build system
2. **Fortran library** (added by FPM or CMake): Assertions for the tests, and the execution of the main program


## Installation

### 1. Install Python Runner

#### From GitHub

```bash
pip install git+https://github.com/yokotakohei/fortran-test-framework.git#subdirectory=fortest
```

#### For Development

Clone the repository and install in editable mode:

```bash
git clone https://github.com/yokotakohei/fortran-test-framework.git
cd fortran-test-framework
pip install -e fortest/
```

### 2. Install Fortran Assertions

Choose one method based on your build system:

#### Using CMake (FetchContent)

Add to your `CMakeLists.txt`:

```cmake
include(FetchContent)

FetchContent_Declare(
    fortest-assertions
    GIT_REPOSITORY https://github.com/yokotakohei/fortran-test-framework.git
    GIT_TAG main
    SOURCE_SUBDIR fortran
)
FetchContent_MakeAvailable(fortest-assertions)
```

#### Using FPM

Add to your `fpm.toml`:

```toml
[dependencies]
fortest-assertions = { git = "https://github.com/yokotakohei/fortran-test-framework.git" }
```


## Quick Start

### Test File Naming

fortest automatically discovers test files matching these patterns:
- `test_*.f90`
- `module_test_*.f90`

Test subroutines containing `error_stop` in their name are treated as error-stop tests (see section [Testing Error Stops](#testing-error-stops)).

### 1. Write your Fortran code

```fortran
! module_sample.f90
module sample_module
    use iso_fortran_env, only: real32, int32
    implicit none

contains

    function add_integers(a, b) result(c)
        integer(int32), intent(in) :: a, b
        integer(int32) :: c
        c = a + b
    end function add_integers

end module sample_module
```

### 2. Write your tests

```fortran
! test_module_sample.f90
module test_sample_module
    use fortest_assertions
    use module_sample
    implicit none

contains

    subroutine test_addition()
        integer(int32) :: result
        result = add_integers(2, 3)
        call assert_equal(result, 5_int32, "2 + 3 should equal 5")
    end subroutine test_addition

end module test_sample_module
```

### 3. Add the main program to your build

`fortest` writes the main program to `fortest_main.f90` in the directory of the tests. The build system must know it as `fortest_main`.

With FPM, this is automatic for the directory `test`. If your `fpm.toml` has `auto-tests = false`, add:

```toml
[[test]]
name = "fortest_main"
source-dir = "test"
main = "fortest_main.f90"
```

With CMake, run `fortest generate test/` once, so that the file exists. Then add to your `CMakeLists.txt`:

```cmake
enable_testing()
add_executable(fortest_main
    test/test_sample_module.f90
    test/fortest_main.f90
)
target_link_libraries(fortest_main PRIVATE your_library fortest::assertions)
add_test(NAME fortest_main COMMAND fortest_main)
```

### 4. Run your tests

```bash
fortest
```

This generates the main program, builds it, and runs all tests of the directory `test`. Another directory can be specified, for example `fortest path/to/tests/`. With CMake, configure the project first, for example with `cmake -S . -B build`.


## Available Assertions

### Basic Assertions

#### Integer Types

Supports `int8`, `int16`, `int32`, and `int64` from `iso_fortran_env`:

```fortran
use fortest_assertions
use iso_fortran_env, only: int8, int16, int32, int64

! int8 comparison
call assert_equal(actual_i8, expected_i8, "test name")

! int16 comparison
call assert_equal(actual_i16, expected_i16, "test name")

! int32 comparison
call assert_equal(actual_i32, expected_i32, "test name")

! int64 comparison
call assert_equal(actual_i64, expected_i64, "test name")
```

#### Real Types

Supports `real32` and `real64` with optional tolerance:

```fortran
use iso_fortran_env, only: real32, real64

! real32 comparison (with optional tolerance)
call assert_equal(actual_r32, expected_r32, "test name", tol=1.0e-6)

! real64 comparison (with optional tolerance)
call assert_equal(actual_r64, expected_r64, "test name", tol=1.0d-12)
```

#### Complex Types

Supports `complex(real32)` and `complex(real64)` with optional tolerance:

```fortran
! complex(real32) comparison
call assert_equal(actual_c32, expected_c32, "test name", tol=1.0e-6)

! complex(real64) comparison
call assert_equal(actual_c64, expected_c64, "test name", tol=1.0d-12)
```

Note: For complex numbers, both real and imaginary parts must satisfy the tolerance.

#### Logical and Character Types

```fortran
! Logical comparison
call assert_equal(actual_bool, expected_bool, "test name")

! Character comparison (exact match)
call assert_equal(actual_str, expected_str, "test name")

! Logical assertions
call assert_true(condition, "test name")
call assert_false(condition, "test name")
```

### Array Assertions

#### Integer Arrays

```fortran
! int8 array
call assert_array_equal(actual_arr_i8, expected_arr_i8, "test name")

! int16 array
call assert_array_equal(actual_arr_i16, expected_arr_i16, "test name")

! int32 array
call assert_array_equal(actual_arr_i32, expected_arr_i32, "test name")

! int64 array
call assert_array_equal(actual_arr_i64, expected_arr_i64, "test name")
```

#### Real Arrays

```fortran
! real32 array (with optional tolerance)
call assert_array_equal(actual_arr_r32, expected_arr_r32, "test name", tol=1.0e-6)

! real64 array (with optional tolerance)
call assert_array_equal(actual_arr_r64, expected_arr_r64, "test name", tol=1.0d-12)
```

#### Complex Arrays

```fortran
! complex(real32) array (with optional tolerance)
call assert_array_equal(actual_arr_c32, expected_arr_c32, "test name", tol=1.0e-6)

! complex(real64) array (with optional tolerance)
call assert_array_equal(actual_arr_c64, expected_arr_c64, "test name", tol=1.0d-12)
```

#### Character Arrays

```fortran
! character array (exact match, no trimming)
call assert_array_equal(actual_arr_str, expected_arr_str, "test name")
```


## Testing Error Stops

fortest can automatically detect when a test subroutine correctly triggers `error stop`.

Name your test subroutine with `error_stop` in the name:

```fortran
! test_module_sample.f90
module test_sample_module
    use my_module
    implicit none

contains

    subroutine test_error_stop_divide_by_zero()
        ! This will trigger error stop, which is expected
        call divide_by_zero(0.0)
    end subroutine test_error_stop_divide_by_zero

end module test_sample_module
```

When a test subroutine name contains `error_stop`, fortest will:
1. Run it as the first test of a new process
2. Mark it as `PASS` if it ends with `error stop`, and as `FAIL` if it runs to its end
3. Mark it as `ERROR` if it ends with a runtime error, a signal, or a plain `stop`
4. Continue running the other tests


## Examples

The `examples/` directory contains the same sample code and tests for CMake (`cmake/`), FPM (`fpm/`), and Make (`make/`). These projects do not register `fortest_main`, so `fortest` cannot run their tests as they are. The section [Quick Start](#quick-start) shows what must be added.

Make is not supported by `fortest`. Use `fortest generate`, and compile the generated file with your own rules.


## Generating a Main Program

`fortest generate` writes one main program that runs all tests of a directory:

```bash
fortest generate test/
```

It creates `test/fortest_main.f90`. Add this file to your build and to your repository. The tests can then be built and run without Python. Run the command again after adding, renaming, or removing a test. In CI, run `fortest generate --check --strict test/`. It exits with 1 if the file is missing or outdated, and with 2 if there is an error or a warning.

The command finds the subroutines without arguments whose names start with `test_`, in the modules of the files `test_*.f90` and `module_test_*.f90` directly inside the directory. It shows a warning for each `test_*` procedure that it cannot run, and for each test file in a subdirectory. With `--strict`, a warning is an error. The names of test modules must not start with `fortest_`.

Do not write `private` in test modules. The main program cannot call a private test, so the command stops with an error. If you need `private`, add `public :: test_name` for each test.

Comments directly before a test, without a blank line between them, can contain directives:

```fortran
!> The first line of this comment is shown in the results.
!@x_fail compiler=ifx: reason of the known failure
subroutine test_nested_copy()
```

| Directive | Meaning |
|---|---|
| `!@skip reason` | The test is not executed |
| `!@x_fail reason` | The test is known to fail. The run fails if the test passes |
| `!@error_stop code=3 message="text"` | The test must end with `error stop`. `code` and `message` are optional, but recommended, because a runtime error may otherwise look like the expected end |

`skip` and `x_fail` can be limited to one compiler with `compiler=gfortran: ` or `compiler=ifx: ` before the reason.


## Command Line Options

```
fortest [directory] [options]
fortest generate directory [--check] [--strict]
```

| Option | Meaning |
|---|---|
| `--timeout SECONDS` | Time limit for the execution of all tests (default: 300) |
| `--strict` | Treat warnings about the test files as errors |
| `-v`, `--verbose` | Show the commands that are executed |
| `--version`, `-h`, `--help` | Show the version or the help |
| `--compiler`, `--flag` | Compiler and compiler flags (only with FPM) |
| `--filter TEXT` | Run only the tests whose `module.procedure` contains the text (only with FPM) |
| `--list` | Show the names of the tests (only with FPM) |
| `--report FILE` | Write the results as tab-separated text (only with FPM) |
| `--no-isolation` | Run all tests in one process, for a debugger (only with FPM) |
| `--no-color` | Do not color the output (only with FPM) |
| `--build-dir DIRECTORY` | Build directory (only with CMake, default: `build`) |

With CMake, start the executable itself to use the options that are only available with FPM, for example `build/fortest_main --filter addition`.

The exit code is 0 if all tests succeed, 1 if a test fails or the time limit is exceeded, and 2 if the tests cannot be built or run. With FPM, the exit code of the main program is returned unchanged.

If your test directory itself has the name `generate`, write `fortest ./generate` to run its tests.

An endless loop is stopped only by the time limit. `ctest` has its own limit, and `fpm test` has none. If you stop the main program itself from outside, also stop its child process, for example by stopping the whole process group.


## Output Example

```
Build system: fpm (/home/user/project)
test/fortest_main.f90 is up to date (3 tests).
Project is up to date
fortest-executable: build/gfortran_28D735481485AC18/test/fortest_main
Running test_module_sample.test_add_integers
[PASS] add_integers(2, 3) should return 5
Running test_module_sample.test_multiply_real
[FAIL] multiply_real(0.0, 100.0) should return 0.0
       expected = 1.00000000E+00 vs actual = 0.00000000E+00
Running test_module_sample.test_error_stop_divide_integer_zero_division
ERROR STOP Zero division error.

Results
[PASS] test_module_sample.test_add_integers: Test of add_integers.
[FAIL] test_module_sample.test_multiply_real: Test of multiply_real.
    1 of 1 assertions failed
[PASS] test_module_sample.test_error_stop_divide_integer_zero_division

Total: 3
PASS: 2
FAIL: 1
ERROR: 0
X_FAIL: 0
X_PASS: 0
SKIP: 0
```


## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## License

MIT License

## Author

Kohei Yokota

## Repository

https://github.com/yokotakohei/fortran-test-framework