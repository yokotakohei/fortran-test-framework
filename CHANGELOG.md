# Change log

## 0.4.0 (2026-12-31)

Tests need no changes. Their results, the exit codes, the file of `--report`, and the generated `fortest_main.f90` are the same as with version 0.3.0. Only the standard output looks different.

**A script that reads the standard output must be changed.** Use the file of `--report` instead, which contains the results of all tests and has not changed.

### Output that changes

- The name and the description of a test are shown as a heading before its assertions. The lines that started with `Running ` no longer exist.
- The results of the assertions are indented below the heading. A main program that calls the assertions itself, without `fortest_runner`, shows them as before.
- The results at the end no longer contain the tests with the result `PASS`, so that failures are easy to find. The numbers of tests are shown as before.
- The results at the end show the names of the failed assertions, up to 10 for each test.

## 0.3.0 (2026-12-30)

Tests that were written for version 0.2.0 need no changes, and have the same results.

### Added

- `assert_array_equal` compares arrays of one to seven dimensions. Arrays of different shapes are not equal, even if they have the same number of elements.

## 0.2.0 (2026-12-30)

**Tests that succeeded with version 0.1.0 may fail with this version.** In most cases, this shows a failure that was overlooked before.

### Results that change

| Change | What to do |
|---|---|
| An array that contains NaN is not equal to anything | Use `assert_nan` for the elements that must be NaN |
| Strings that differ in trailing blanks are not equal, including arrays of strings | Use `trim` for a comparison that ignores blanks |
| A tolerance that is negative, NaN, or infinite is a failure | Correct the tolerance |
| Equal values are equal with `tol=0` | Nothing. A false failure disappears |
| Infinities of the same sign are equal | Nothing. A false failure disappears |
| A test without assertions is a failure | Add an assertion. `error_stop` tests are not affected |
| A test with a failed assertion is a failure, regardless of the assertions after it | Correct the test |
| A test that ends before its end, for example by `stop` or `error stop`, is a failure | Correct the test, or add `!@error_stop` if it must stop |
| An `error_stop` test that ends with a runtime error, a signal, a plain `stop`, or after a failed assertion is a failure | Correct the test |
| `print_summary` ends the program with exit code 1 after a failure | Pass `stop_on_failure=.false.` to continue |

### Usage that changes

| Change | What to do |
|---|---|
| All tests of a directory have one main program, `fortest_main.f90` | The `fortest` command creates it. Add it to the repository |
| The tests are built by fpm or CMake | Register `fortest_main` with `add_executable` and `add_test` in CMake, or with `[[test]]` in fpm if `auto-tests = false` |
| `fortest` no longer works with make or without a build system | Make it a project of fpm or CMake, or compile the output of `fortest generate` yourself |
| Files and patterns cannot be specified | Specify the directory, and select tests with `--filter` |
| `--compiler` is not available with CMake, and `--build-dir` not with fpm | Configure the CMake project with the compiler. fpm chooses its own directory |
| A test file that contains a main program is an error | Rewrite it as a module procedure, or rename the file. Version 0.1.0 treats such a file as an `error stop` test: it fails if it ends normally, and succeeds if it terminates abnormally |
| A comment that starts with `!@` is a directive | Rewrite other comments of this form in test files |
| A test file with lines of the preprocessor is an error | Move the conditional code to another file |
| A test module whose name starts with `fortest_` is an error | Rename the module |
| A `private` test is an error | Remove `private`, or add `public :: test_name` |

### Added

- Directives for skipped tests, known failures, and the expected exit code and message of `error stop`: `!@skip`, `!@x_fail`, and `!@error_stop`.
- `assert_nan`, `skip_test`, and assertions for arrays of logical values.
- A relative tolerance, `rtol`, for real and complex numbers.
- `fortest generate` with `--check` and `--strict`. The tests can be built and run without Python.
- The options `--timeout`, `--strict`, `--flag`, `--filter`, `--list`, `--report`, `--no-isolation`, and `--no-color`.
- Support for ifx.

### Fixed

- The name of a test module may differ from the name of its file, and a file may contain several modules.
- After an abnormal termination, the remaining tests are executed.
- A failed assertion shows the values with enough digits, and the first mismatch of an array.

## 0.1.0 (2026-01-04)

First version: assertions for scalars and one-dimensional arrays, and the command `fortest`, which finds test procedures and compiles a program for each of them.
