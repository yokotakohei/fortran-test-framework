# fortest

fortest finds test procedures in Fortran modules, runs them with [fpm](https://fpm.fortran-lang.org/) or CMake, and reports the result of each test.

`test/test_division.f90`:

```fortran
module test_division
    use fortest_assertions, only : assert_equal
    use division, only : divide
    implicit none
contains
    !> The remainder is ignored.
    subroutine test_quotient()
        call assert_equal(divide(7, 2), 3, "7 / 2")
        call assert_equal(divide(-6, 3), -2, "-6 / 3")
    end subroutine

    !> Division by zero stops the program.
    !@error_stop message="division by zero"
    subroutine test_division_by_zero()
        call assert_equal(divide(1, 0), 0, "not reached")
    end subroutine
end module
```

The command `fortest` builds and runs this file. The main program of the tests then shows:

```text

test_division.test_quotient: The remainder is ignored.
  [PASS] 7 / 2
  [PASS] -6 / 3

test_division.test_division_by_zero: Division by zero stops the program.

Results
Total: 2
PASS: 2
FAIL: 0
ERROR: 0
X_FAIL: 0
X_PASS: 0
SKIP: 0
```

- The name and the description of each test stand before its assertions. The results at the end list only the tests that did not pass. Use `--report` to get the results of all tests.
- A test that stops, crashes, or executes no assertion is reported as a failure, and the remaining tests are still run.
- Tests for `error stop`, known failures, and skipped tests are marked by comments.
- The generated main program is an ordinary source file. Once it exists, the tests can be built and run without Python.


## Installation

fortest consists of a Python command and a Fortran library.

The command needs Python 3.12 or newer:

```bash
pip install "git+https://github.com/yokotakohei/fortran-test-framework.git@v0.4.0#subdirectory=fortest"
```

The library is downloaded by fpm or CMake. The next section shows the required settings.


## The first test

Create a directory with the test above as `test/test_division.f90`, and the following file.

`src/division.f90`:

```fortran
module division
    implicit none
contains
    function divide(dividend, divisor) result(quotient)
        integer, intent(in) :: dividend
        integer, intent(in) :: divisor
        integer :: quotient

        if (divisor == 0) error stop "division by zero"
        quotient = dividend / divisor
    end function
end module
```

### With fpm

`fpm.toml`:

```toml
name = "sample"

[dev-dependencies]
fortest-assertions = { git = "https://github.com/yokotakohei/fortran-test-framework.git", tag = "v0.4.0" }
```

Run the tests:

```bash
fortest
```

This writes the main program `test/fortest_main.f90`, builds it, and runs it. fpm finds it automatically in the directory `test`. If your project switches this off, or if the tests are in another directory, register the main program.

Addition to `fpm.toml` for `auto-tests = false`:

```toml
[build]
auto-tests = false

[[test]]
name = "fortest_main"
source-dir = "test"
main = "fortest_main.f90"
```

### With CMake

CMake 3.18 or newer is needed for `SOURCE_SUBDIR`.

`CMakeLists.txt`:

```cmake
cmake_minimum_required(VERSION 3.18)
project(sample LANGUAGES Fortran)

# Download the library of fortest.
include(FetchContent)
FetchContent_Declare(
    fortest-assertions
    GIT_REPOSITORY https://github.com/yokotakohei/fortran-test-framework.git
    GIT_TAG v0.4.0
    SOURCE_SUBDIR fortran
)
FetchContent_MakeAvailable(fortest-assertions)

# The library to test. Other targets find its module files in the directory "mod".
add_library(division src/division.f90)
set_target_properties(division PROPERTIES Fortran_MODULE_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/mod)
target_include_directories(division PUBLIC ${CMAKE_CURRENT_BINARY_DIR}/mod)

# The main program of the tests, with all test files.
enable_testing()
add_executable(fortest_main test/test_division.f90 test/fortest_main.f90)
target_link_libraries(fortest_main PRIVATE division fortest::assertions)
add_test(NAME fortest_main COMMAND fortest_main)
```

The main program must exist when the project is configured for the first time. After that, `fortest` is sufficient:

```bash
fortest generate test/
cmake -S . -B build
fortest
```

With CMake, `ctest` shows the results of the single tests only if one of them fails. To see them always, start `build/fortest_main`. Add each new test file to `add_executable`.

### When a test fails

If the first assertion wrongly expects 4, the exit code is 1, and the output is:

```text

test_division.test_quotient: The remainder is ignored.
  [FAIL] 7 / 2
         expected = 4 vs actual = 3
  [PASS] -6 / 3

test_division.test_division_by_zero: Division by zero stops the program.

Results
[FAIL] test_division.test_quotient: The remainder is ignored.
    1 of 2 assertions failed
    - 7 / 2

Total: 2
PASS: 1
FAIL: 1
ERROR: 0
X_FAIL: 0
X_PASS: 0
SKIP: 0
```

The results show the names of the first 10 failed assertions of each test, and the number of the others. The values stand only below the heading of the test.

The texts of `stop` and `error stop`, such as `ERROR STOP division by zero`, appear in addition, on the standard error.

### Without the command

Keep `test/fortest_main.f90` in your repository. `fpm test`, or `ctest` after a build, then runs the tests without Python. Run `fortest` or `fortest generate test/` again after adding, renaming, or removing a test.

The directory [`examples`](examples) has the same tests as a project for fpm, for CMake, and for make. fortest does not call make. That example compiles the generated file with its own rules, and runs the tests with `make test`.


## Writing tests

- Test files have the name `test_*.f90` or `module_test_*.f90`. Those in subdirectories are not run, and cause a warning.
- A test is a subroutine without arguments, directly in a module, whose name starts with `test_`.
- The first line of the `!>` comment before a test is its description. It is shown in the heading of the test, before the assertions. The name of an assertion therefore only needs to say how it differs from the others in the same test.
- Do not write `private` in test modules, because the main program must be able to call the tests. If you need it, add `public :: test_name` for each test.
- Do not use lines of the preprocessor (`#if`) in test files. They are an error.
- The names of test modules must not start with `fortest_`.
- Tests normally run one after another in the same process. A new process is started for each `error_stop` test, and for the remaining tests after a test that ended the process.
- Module variables, open files, and the connections of units, such as a redirected standard error, therefore remain for the next test. Initialize what a test needs at its start.

### Assertions

An assertion that fails does not end the test. The last argument in this table is the name that is shown.

| Procedure | Succeeds if |
|---|---|
| `assert_equal(actual, expected, test_name)` | Two scalars are equal |
| `assert_array_equal(actual, expected, test_name)` | Two arrays have the same shape and equal elements |
| `assert_true(condition, test_name)` | The condition is true |
| `assert_false(condition, test_name)` | The condition is false |
| `assert_nan(actual, test_name)` | A real scalar is NaN |

`assert_equal` and `assert_array_equal` accept integers (`int8`, `int16`, `int32`, `int64`), real and complex numbers (`real32`, `real64`), logical values, and strings. Both values must have the same type. Strings are equal only if their lengths are equal, too. Use `trim` to ignore trailing blanks.

Real and complex numbers have the optional arguments `tol` and `rtol`. Two numbers are equal if

```
abs(actual - expected) <= max(tol, rtol * abs(expected))
```

Without both arguments, `tol` is 1e-6 for `real32` and 1e-12 for `real64`. If only `rtol` is given, `tol` is 0. The default is an absolute tolerance, so give `rtol` for large numbers. NaN is equal to nothing. The real part and the imaginary part of complex numbers are compared separately.

`assert_array_equal` accepts arrays of one to seven dimensions. Both arrays must have the same number of dimensions. Otherwise, the test is not compiled. A failure shows the first different element and the number of different elements.

`test/test_matrix.f90`:

```fortran
module test_matrix
    use fortest_assertions, only : assert_array_equal
    implicit none
contains
    !> Rows and columns are exchanged.
    subroutine test_transpose()
        integer :: matrix(2, 3)

        matrix = reshape([1, 2, 3, 4, 5, 6], [2, 3])
        call assert_array_equal(transpose(matrix), reshape([1, 3, 5, 2, 4, 0], [3, 2]), "transpose")
    end subroutine
end module
```

The last expected element is wrong, so the output is:

```text

test_matrix.test_transpose: Rows and columns are exchanged.
  [FAIL] transpose
         Arrays differ at index (3, 2): expected = 0 vs actual = 6 (1 of 6 elements differ)
```

The index is counted from 1, regardless of the lower bounds of the arrays. The first element is the first one in the memory order of Fortran, in which the leftmost index changes fastest.

### Skipped tests, known failures, and error stop

A comment that starts with `!@`, directly before a test and without a blank line in between, is a directive.

| Directive | Meaning |
|---|---|
| `!@skip reason` | The test is not executed |
| `!@x_fail reason` | The test is known to fail. The run fails if it passes, so that the directive is removed after the defect is fixed |
| `!@error_stop code=3 message="text"` | The test must end with `error stop`, or with `stop` and a nonzero code. `code` is the exit code, and `message` is a part of the text. Both are optional |

`skip` and `x_fail` can be limited to one compiler with `compiler=gfortran: ` or `compiler=ifx: ` before the reason. A test with `error_stop` in its name does not need the directive `!@error_stop`.

If a test can only decide while it runs, it can call `skip_test`, and must then return.

`test/test_features.f90`:

```fortran
module test_features
    use, intrinsic :: ieee_arithmetic, only : ieee_quiet_nan, ieee_value
    use, intrinsic :: iso_fortran_env, only : compiler_version, real64
    use fortest_assertions
    implicit none
contains
    !> Every assertion can be used several times in a test.
    subroutine test_assertions()
        call assert_equal(2 + 3, 5, "integer")
        call assert_equal(0.1_real64 + 0.2_real64, 0.3_real64, "default tolerance")
        call assert_equal(1000.1_real64, 1000.0_real64, "relative tolerance", rtol=1.0e-3_real64)
        call assert_equal((1.0, 2.0), (1.0, 2.1), "complex number", tol=0.2)
        call assert_equal(trim("text  "), "text", "string")
        call assert_array_equal([1, 2, 3], [1, 2, 3], "array")
        call assert_true(2 > 1, "true condition")
        call assert_false(2 < 1, "false condition")
        call assert_nan(ieee_value(1.0, ieee_quiet_nan), "NaN")
    end subroutine

    !> The test is skipped while it runs.
    subroutine test_large_file()
        logical :: exists

        inquire (file="large_file.dat", exist=exists)
        if (.not. exists) then
            call skip_test("large_file.dat does not exist")
            return
        end if
        call assert_true(exists, "large_file.dat")
    end subroutine

    !@skip needs a license server
    subroutine test_license()
        call assert_true(.false., "not executed")
    end subroutine

    !> Halves are rounded to the even number.
    !@x_fail nint rounds halves away from zero
    subroutine test_rounding()
        call assert_equal(nint(2.5), 2, "nint(2.5)")
    end subroutine

    !@skip compiler=ifx: the text is that of gfortran
    subroutine test_compiler()
        call assert_equal(index(compiler_version(), "GCC"), 1, "name of the compiler")
    end subroutine
end module
```


## Results and exit codes

| Result | Meaning | The run |
|---|---|---|
| `PASS` | The test ran to its end, and all of its assertions passed. Or an `error_stop` test stopped as required | succeeds |
| `FAIL` | An assertion failed, no assertion was executed, or an `error_stop` test did not stop as required | **fails** |
| `ERROR` | The test ended before its end, for example by `stop`, `error stop`, or a runtime error | **fails** |
| `X_FAIL` | A test with `x_fail` failed | succeeds |
| `X_PASS` | A test with `x_fail` passed | **fails** |
| `SKIP` | The test was not executed, or called `skip_test` | succeeds |

| Exit code of `fortest` | Meaning |
|---|---|
| 0 | The run succeeded |
| 1 | A test failed, or the time limit was exceeded |
| 2 | The tests could not be built or run, or an argument is wrong |
| 130 | The command was interrupted |

With fpm, the exit code of the main program is returned unchanged. With `--no-isolation`, it can therefore also be the exit code of a test that stopped.


## Command line

```
fortest [directory] [options]
fortest generate directory [--check] [--strict]
```

`fortest` runs the tests of one directory, which is `test` by default. It uses the nearest `fpm.toml` or `CMakeLists.txt` with `project()`, from this directory upwards.

| Option | Meaning |
|---|---|
| `--timeout SECONDS` | Time limit for the execution of all tests (default: 300) |
| `--strict` | Treat warnings about the test files as errors |
| `-v`, `--verbose` | Show the commands that are executed |
| `--version`, `-h`, `--help` | Show the version or the help |
| `--compiler`, `--flag` | Compiler and compiler flags (only with fpm) |
| `--filter TEXT` | Run only the tests whose `module.procedure` contains the text (only with fpm) |
| `--list` | Show the names of the tests without running them (only with fpm) |
| `--report FILE` | Write the results of all tests as tab-separated text (only with fpm) |
| `--no-isolation` | Run all tests in one process, for a debugger (only with fpm) |
| `--no-color` | Do not color the output (only with fpm). The environment variable `NO_COLOR` has the same effect |
| `--build-dir DIRECTORY` | Build directory (only with CMake, default: `build`) |

The main program itself also has the options `--filter`, `--list`, `--report`, `--no-isolation`, and `--no-color`. Use them with CMake, or without Python.

With fpm:

```bash
fpm test fortest_main -- --filter by_zero
```

With CMake:

```bash
build/fortest_main --filter by_zero
```

`fortest generate` only writes `fortest_main.f90` into the directory. With `--check`, it writes nothing, and exits with 1 if the file is missing or outdated. The exit code is 2 after an error, and with `--strict` also after a warning. If your test directory itself has the name `generate`, write `fortest ./generate` to run its tests.


## Continuous integration

Run these commands in CI:

```bash
fortest generate --check --strict test/
fortest
```

The first one fails if a test was added without updating `fortest_main.f90`, or if a test file has a test that cannot be run. The second one fails if a test fails.


## Limitations

Failures that may be overlooked:

- If the main program is started directly with `--no-isolation`, all tests run in one process, and a test that calls `stop` ends it with exit code 0. This looks like a success. `fortest --no-isolation` reports it with exit code 2.
- Add `code` or `message` to `!@error_stop`. Without them, a stop for another reason than the intended one also passes. `message` must not contain `ERROR STOP`, because this text comes from the compiler, and is not compared.
- `code` alone cannot distinguish `error stop` from another termination that has the same exit code and writes nothing to the standard error.
- On Windows, a program that is ended by a signal such as `SIGTERM` has the exit code 3, and cannot be distinguished from `error stop 3`. An `error_stop` test without `message` may therefore pass. `code=3` does not prevent this.

Restrictions:

- If a test changes the current directory, a main program that is started directly may end with exit code 2, because it no longer finds its temporary files. `--work-directory` with an absolute path avoids this. `fortest` does so with fpm, but not with CMake.
- Do not specify a device, such as `/dev/null`, or a link for `--report` when you start the main program directly. It may be deleted and replaced by a file. `fortest` rejects such a path.
- An endless loop is stopped only by the time limit of `fortest` or CTest. `fpm test` has none. If you stop a main program that you started directly, also stop its child process, for example with the whole process group.
- If CTest stops the main program after a timeout, a directory `fortest-*` remains in the working directory of the test. It can be deleted when no tests are running.
- If `fortest` itself is killed (`SIGKILL`), the processes of the tests and their temporary directory remain.
- With CMake, set environment variables for the test with the property `ENVIRONMENT`. `ENVIRONMENT_MODIFICATION` is ignored when `fortest` checks the main program before the run. If the program cannot start without these variables, the exit code is 2.
- On Windows, the paths of the project must not contain characters outside the code page of the system, such as Japanese characters on an English system.
- Generators of CMake with several configurations, such as Visual Studio, Xcode, and Ninja Multi-Config, are not supported.

fortest has been tested with:

| System | Compiler | fpm | CMake | Python |
|---|---|---|---|---|
| Ubuntu 24.04 | gfortran 13, gfortran 14, ifx 2026.3 | 0.9.0, 0.14.0 | 3.28, 3.31 | 3.12 |
| Windows 11 | gfortran 12.2 | 0.10.1 | 4.4 (with Ninja) | 3.12 |
| macOS 15 (arm64) | gfortran 14 | 0.14.0 | 4.5 | 3.12 |
| Windows Server 2025 | gfortran 15.2 | 0.14.0 | 4.5 (with Ninja) | 3.12 |

Not tested: other compilers, ifx on Windows, and shared libraries built by fpm.


## Migration from version 0.2.0 or 0.3.0

Tests need no changes. Update the command and the library to the same version. Scripts that read the standard output of the tests must be changed, because it looks different since version 0.4.0. Use the file of `--report` instead.


## Migration from version 0.1.0

Tests that succeeded with version 0.1.0 may now fail, because failures were overlooked. The [change log](CHANGELOG.md) lists all cases. The test files usually need no changes, but the build does:

1. Install the command and the library in the same version, as shown above.
2. With fpm, nothing else is needed if automatic tests are on. With `auto-tests = false`, add the `[[test]]` section for `fortest_main`.
3. With CMake, run `fortest generate test/`, and add `enable_testing`, `add_executable`, and `add_test` for `fortest_main`.
4. A project that is built with make, or without a build system, must compile the generated file itself, as in `examples/make`.
5. Specify a directory instead of files or patterns: `fortest test/ --filter text` instead of `fortest test/test_text.f90`.
6. Add `test/fortest_main.f90` to your repository.


## Contributing

Issues and pull requests are welcome. The behavior is described in the [specification](docs/spec/fortest.md), and the structure in the [design](docs/design.md). [Testing fortest](docs/testing.md) explains how to run the tests.


## License

[MIT License](LICENSE), Kohei Yokota
