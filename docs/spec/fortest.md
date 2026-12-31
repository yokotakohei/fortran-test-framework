# fortest specification

This document specifies fortest. The design is described in [`docs/design.md`](../design.md).

- "Must" marks a requirement, and "may" marks an option.
- Every item has a number, and tests refer to it. Numbers must not be reassigned, and the number of a withdrawn item must not be reused.

## Writing tests

```fortran
!> Tests of the error module.
module test_error
    use fortest_assertions, only : assert_equal, assert_true
    use my_error, only : error_type
    implicit none

contains

    !> ERROR-3 A new status is success.
    subroutine test_initial_status()
        type(error_type) :: status

        call assert_true(status%ok(), "ok")
        call assert_equal(status%code, 0, "code")
    end subroutine


    !> TABLE-7 Nested components are copied.
    !@x_fail compiler=ifx: the inner component is lost in ifx 2026.3
    subroutine test_nested_copy()
        ...
    end subroutine


    !> DIVIDE-2 Division by zero stops the program.
    !@error_stop code=3
    subroutine test_zero_division()
        call divide(1, 0)
    end subroutine
end module
```

## Discovery (DISCOVER)

- **DISCOVER-1** The target files are `test_*.f90` and `module_test_*.f90`, directly inside the specified directory. File names are case-sensitive.
- **DISCOVER-2** A `subroutine` that is directly inside a module, has a name starting with `test_`, and has no arguments is a test. Fortran names are case-insensitive.
- **DISCOVER-3** The module name must be taken from the `module` statement in the source. It may differ from the file name. One file may contain several modules.
- **DISCOVER-4** Internal procedures, declarations inside an `interface`, and anything inside comments or strings must not be treated as tests.
- **DISCOVER-5** A `test_*` procedure that cannot be called as a test must not be treated as a test, and must cause a warning. These are procedures with arguments, functions, `entry` statements, `module procedure` bodies, and procedures inside a `submodule` or outside a module. The same applies to the declaration `module subroutine test_*` without arguments in an `interface`, if the module that contains it has no body for it. The other procedures of DISCOVER-4 need no warning. The warning must include the file name and the line number.
- **DISCOVER-6** If a target file contains a main program, with or without a `program` statement, generation must fail with an error that shows the file name. The error must advise the user to rewrite the program as a module procedure, or to rename the file so that it is not a target. A file that has the word `program` only in comments or strings must not be regarded as containing a main program.
- **DISCOVER-7** Declarations written with continuation lines (`&`) must be read correctly.
- **DISCOVER-8** Tests must be ordered by file name, and within a file by their order in the source. File names are compared by the code points of their characters. The order must not depend on the environment.
- **DISCOVER-9** Finding no test must be an error.
- **DISCOVER-10** If a target procedure is `private` and cannot be called from the main program, generation must fail with an error that shows the file name and the line number. This must be determined from the `private` statement, `private :: name`, `public :: name`, and the `public` statement. The README must recommend not writing `private` in test modules.
- **DISCOVER-11** A target file without tests must cause a warning. A file directly inside the directory must also cause a warning if its name differs from that of a target file only in the case of the letters, or has another extension of Fortran (`.f95`, `.f03`, `.f08`, `.f18`, `.f`, `.for`, or `.ftn`).
- **DISCOVER-12** If a target file cannot be read reliably, generation must fail with an error that shows the file name and the line number. This includes a line of the preprocessor (`#`), because the tests may depend on it, and a program unit whose end is not found.
- **DISCOVER-13** An `include` line outside a procedure must cause a warning, because the included file is not examined.
- **DISCOVER-14** Two modules with the same name in one directory must make generation fail with an error that shows both places. If only one of them were built, the tests of the other one would be missing.
- **DISCOVER-15** Lines for OpenMP (`!$ `) that seem to define a `test_*` procedure must cause a warning, because they are comments without OpenMP. This must also be found if the statement is divided by continuation lines, some of which may be ordinary lines. If the source cannot be read with these lines, this must also cause a warning.
- **DISCOVER-16** A file with the name of a target file in a subdirectory, at any depth, must cause a warning. Its tests must not be run. The following subdirectories must not be examined: those whose names start with `.`, the directory of `--build-dir`, those that contain `CMakeCache.txt`, `build` in a directory that contains `fpm.toml`, and symbolic links to directories. A subdirectory that cannot be read must cause a warning.
- **DISCOVER-17** A module that contains tests and whose name starts with `fortest_` must make generation fail with an error that advises the user to rename it, because the generated program uses such names itself.

## Directive comments (DIRECTIVE)

A directive is written as `!@name` in the consecutive comments immediately before a procedure.

- **DIRECTIVE-1** `!@x_fail reason`: a test that is known to fail.
- **DIRECTIVE-2** `!@skip reason`: a test that must not be executed.
- **DIRECTIVE-3** `!@error_stop`: a test that is expected to end with `error stop`. `code=integer` may specify the exit code, and `message="string"` may specify a string contained in the standard error. They are separated by blanks, and their order is free. A quotation mark inside the string is written twice. The string must not be empty. Anything else after `!@error_stop` must make generation fail with an error.
- **DIRECTIVE-4** `x_fail` and `skip` must have a reason. Without one, generation must fail with an error.
- **DIRECTIVE-5** `x_fail` and `skip` may have the condition `compiler=gfortran` or `compiler=ifx`. The condition and the reason are separated by `: `. If the condition does not hold, the test must be treated as if it had no directive. The condition must be evaluated at run time, and the generated file must be the same for all compilers. A text that starts with `compiler=` but does not have this form must make generation fail with an error.
- **DIRECTIVE-6** An unknown directive, including a misspelled one, must make generation fail with an error. It must not be silently ignored.
- **DIRECTIVE-7** The first line of the `!>` comment is the description of the test. It must be shown after the name of the test, in the heading of RUN-12 and in the results of RUN-2 if the test is listed there. Without such a comment, only the name must be shown.
- **DIRECTIVE-8** A procedure with `error_stop` in its name must be treated as if it had `!@error_stop`, even without the directive.
- **DIRECTIVE-9** Several directives must be handled in the following order.
  1. If there is a `skip` whose condition holds, the test must not be executed, regardless of the other directives.
  2. `PASS`, `FAIL`, or `ERROR` must be determined according to `error_stop`.
  3. If there is an `x_fail` whose condition holds, that result must be changed to `X_FAIL` or `X_PASS`.
- **DIRECTIVE-10** The same directive must be written at most once for a test, regardless of its condition. Otherwise, generation must fail with an error. For a test that fails with both compilers, `x_fail` can be written without a condition, with a reason that covers both.
- **DIRECTIVE-11** A directive that does not belong to a test must make generation fail with an error. Examples are a directive that is separated from the procedure by a blank line, that stands behind a statement, or that precedes a procedure that is not a test. The same applies to a known directive that is written in another form, such as `!> @skip` or `! @skip`.

## Results (RESULT)

The result of a test must be exactly one of the following.

| Result | Condition | Overall outcome |
|---|---|---|
| `PASS` | The test ran to its end, and one or more assertions were executed and all passed | Success |
| `FAIL` | An assertion failed, or no assertion was executed | **Failure** |
| `ERROR` | The test did not run to its end (abnormal termination or `stop`) | **Failure** |
| `X_FAIL` | An `x_fail` test reached a state that corresponds to `FAIL` or `ERROR` | Success |
| `X_PASS` | An `x_fail` test reached a state that corresponds to `PASS` | **Failure** |
| `SKIP` | The test was not executed | Success |

A timeout is not the result of a test. It is a failure of the whole run (COMMAND-6).

- **RESULT-1** If a test has several assertions and at least one fails, the result must be `FAIL`, regardless of the order of the failures.
- **RESULT-2** After an assertion fails, the rest of the test must continue. All failed assertions must be shown.
- **RESULT-3** A test that ends without executing any assertion must be `FAIL`, and this reason must be shown.
- **RESULT-4** A test that ends before its end must be `ERROR`, regardless of the assertions executed so far. This includes `stop` with exit code 0.
- **RESULT-5** If a test terminates abnormally, all remaining tests must still be executed.
- **RESULT-6** `X_PASS` must make the whole run fail. This prevents a directive from being left behind after the defect is fixed.
- **RESULT-7** The reasons of `X_FAIL` and `SKIP` must be shown.
- **RESULT-8** An `error_stop` test must be `PASS` if it ends before its end and has no failed assertion. If it runs to its end, it must be `FAIL`. It may have no assertions.
- **RESULT-9** If `error_stop` has `code` or `message`, the test must be `PASS` only if they also match. Text that the runtime library of the compiler adds to the standard error must not be compared with `message`. The string of `error stop` or `stop` itself must be compared.
- **RESULT-10** An `error_stop` test must be `ERROR` in the following cases. The first three apply even if `code` or `message` is specified.
  - It ended with `stop` and exit code 0.
  - The standard error has a line that starts with `Fortran runtime error:`, `Operating system error:`, `Internal Error:`, `forrtl: severe`, or `forrtl: error`.
  - The standard error contains `Program received signal`, or `Error allocating ` directly followed by a digit.
  - `code` is not specified, and the exit code represents termination by a signal.
- **RESULT-11** A procedure may call `call skip_test("reason")` to make its result `SKIP`. The call must take effect when the procedure runs to its end, also in `error_stop` and `x_fail` tests. If an assertion has already failed, `FAIL` must take precedence. After the call, the procedure must `return` by itself. If the test ends before its end after the call, it must be judged as if `skip_test` had not been called.
- **RESULT-12** `stop` with a nonzero exit code must be treated in the same way as `error stop`, because some compilers give both the same exit code and the same output. `code` and `message` must be compared in the same way.
- **RESULT-13** An `error_stop` test must be judged only by the standard error of that test. The output of other tests must not affect it.
- **RESULT-14** A call of `reset_stats` in a test must not affect the result of the test. Assertions executed before the call must still count.
- **RESULT-15** In the `Results` at the end, a test with the result `FAIL` or `ERROR` must be shown with the names of its failed assertions, in the order of their execution. At most 10 names must be shown for a test, and the number of the remaining ones.

RESULT-10 depends on the output of the compiler's runtime library, so a runtime error may be missed with an unknown compiler. The README must recommend adding `code` or `message` to `error_stop`.

## Assertions (ASSERT)

The arguments of `assert_equal` and `assert_array_equal` must have the names and the order `actual, expected, test_name, tol, rtol`. `tol` and `rtol` are optional, and exist only for real and complex numbers.

- **ASSERT-1** `assert_equal` must compare scalars of `int8`, `int16`, `int32`, `int64`, `real32`, `real64`, `complex(real32)`, `complex(real64)`, `logical`, and `character`.
- **ASSERT-2** `assert_array_equal` must compare arrays of one to seven dimensions of the same types as ASSERT-1. Both arrays must have the same number of dimensions. Otherwise, the call must be a compile-time error.
- **ASSERT-3** Arrays of different shapes must be a failure, and both shapes must be shown. This also applies if the numbers of elements are equal, such as 2×3 and 3×2, or 0×3 and 3×0. Two arrays of size 0 with the same shape must be a success.
- **ASSERT-4** Real numbers must be regarded as equal if `abs(actual - expected) <= max(tol, rtol * abs(expected))`. Equality is included, so that identical values are equal with `tol=0`.
- **ASSERT-5** If both `tol` and `rtol` are omitted, the absolute tolerance must be 1e-6 for `real32` and 1e-12 for `real64`. If only `rtol` is specified, `tol` must be 0.
- **ASSERT-6** If one or both values are NaN, the assertion must fail. The same applies to arrays and complex numbers.
- **ASSERT-7** Infinities of the same sign must be regarded as equal, although their difference is NaN. An infinity and a finite value must be a failure, regardless of the tolerance.
- **ASSERT-8** For complex numbers, ASSERT-4 must be applied to the real part and the imaginary part separately.
- **ASSERT-9** Strings must be compared including their lengths. A difference in trailing blanks must be a failure, and quotation marks and lengths must be shown so that the difference in blanks is visible.
- **ASSERT-10** If arrays are not equal, the index and the values of the first mismatch and the number of mismatches must be shown. The index must have one subscript for each dimension. The first mismatch is the first one in array element order, in which the leftmost subscript changes fastest. The subscripts must be counted from 1, regardless of the lower bounds of the arrays.
- **ASSERT-11** Real numbers must be shown with enough digits to distinguish the values.
- **ASSERT-12** `assert_nan(actual, test_name)` must succeed only for NaN. It must accept `real32` and `real64` scalars.
- **ASSERT-13** `assert_true(condition, test_name)` must succeed only if the condition is true, and `assert_false(condition, test_name)` only if it is false. A failure must show the expected and the actual logical value.
- **ASSERT-14** A negative, NaN, or infinite `tol` or `rtol` must make the assertion fail, and this reason must be shown. Only this reason must be shown, and the values and the shapes of arrays must not be compared.
- **ASSERT-15** If an assertion has failed, `print_summary` must end the program with exit code 1 after showing the counts. With the argument `stop_on_failure=.false.`, it must return instead.
- **ASSERT-16** One call must count as one assertion, regardless of the size of the arrays.
- **ASSERT-17** Large arrays, including sections that are not contiguous, must be compared without exhausting a stack of the default size.

The failures of `assert_array_equal` must be shown as follows.

```text
Arrays differ at index 5: expected = ...                          one dimension
Arrays differ at index (7, 5): expected = ...                     two or more dimensions
Array sizes differ: expected = 2 vs actual = 3                    one dimension
Array shapes differ: expected = (3, 2) vs actual = (2, 3)         two or more dimensions
```

## Generation (GENERATE)

- **GENERATE-1** `fortest generate <directory>` must write one main program that calls all tests in the directory to `<directory>/fortest_main.f90`.
- **GENERATE-2** The same input must always generate the same content. The content must not include dates, absolute paths, the version of fortest, or line endings that depend on the environment.
- **GENERATE-3** If the content does not change, the file must not be rewritten, so that it is not recompiled. A difference only between the line endings LF and CRLF is not a change, because Git may convert them. The same applies to GENERATE-4.
- **GENERATE-4** With `--check`, the command must not write the file, and must check whether the current file matches. If it differs or does not exist, the exit code must be 1.
- **GENERATE-5** If an existing `fortest_main.f90` was not generated by fortest, the command must fail with an error without overwriting it. This must be determined by a marker in the first line.
- **GENERATE-6** Tests with the same name in different modules must be called correctly.
- **GENERATE-7** The generated code must conform to Fortran 2018. Lines must have at most 132 characters, and the number of continuation lines must be within the limit of the standard. The code must compile even with 1,000 tests.
- **GENERATE-8** Once the file is generated, it must be possible to build and run the tests without Python.
- **GENERATE-9** The exit code of `fortest generate` must be 0 if it succeeds, also with warnings (except for GENERATE-10), and 2 if it fails with an error. After an error, the existing file must be unchanged. All errors that are found must be shown, not only the first one. With `--check`, errors take precedence over the exit code 1 of GENERATE-4.
- **GENERATE-10** With `--strict`, a warning must be treated as an error: the exit code must be 2, and the file must not be written. All warnings must be shown. The option must be available for `fortest generate`, also together with `--check`, and for `fortest`, which must then neither build nor run.

## Execution (RUN)

This section specifies the behavior of the main program of the tests, which is the generated one.

- **RUN-1** The exit code must be 0 if the whole run succeeds, 1 if it fails, and 2 for a usage error or an internal error.
- **RUN-2** The `Results` at the end must show the tests whose result is not `PASS`, and the number of tests for each result. The total must always equal the number of selected tests.
- **RUN-3** `--filter string` must run only the tests whose `module_name.procedure_name` contains the string. If there is none, the exit code must be 2.
- **RUN-4** `--list` must show the names of the tests without running them.
- **RUN-5** `--no-isolation` must run the tests in one process, without child processes, for use with a debugger. A notice that abnormal termination cannot be detected must be shown first. `error_stop` tests must be skipped, and the reason must be shown.
- **RUN-6** An unknown argument must result in exit code 2.
- **RUN-7** If the environment variable `NO_COLOR` is set or `--no-color` is given, the output must not be colored.
- **RUN-8** `--report <file>` must write all results in a machine-readable form. The format is described in "Report file" of the design.
- **RUN-9** Temporary files used for the run must not remain, whether it succeeds or fails, except when the main program itself is stopped from outside. Simultaneous runs in the same directory must not affect each other.
- **RUN-10** The program must work even if the path of the executable contains blanks.
- **RUN-11** Withdrawn.
- **RUN-12** Before each test starts, a heading with `module_name.procedure_name` and the description, if there is one, must be shown on the standard output and flushed. After a timeout or abnormal termination, the last heading shown is the test that was running. The heading must be a line of its own, also if the output of the previous test does not end with a line break.
- **RUN-13** `--work-directory <directory>` must specify where temporary files are placed. If it is omitted, they must be placed in the current directory.
- **RUN-14** If the file of `--report` already exists, it must be deleted before the first test is executed, so that a previous result is not mistaken for the current one when the run is stopped.
- **RUN-15** While a test runs, the results of its assertions must be shown below the heading with an indentation. In a main program that does not use `fortest_runner`, they must not be indented.

## The `fortest` command (COMMAND)

- **COMMAND-1** `fortest [directory]` must generate, build, and run in sequence. If the directory is omitted, the target must be `test`.
- **COMMAND-2** Building must be left to the standard commands of the build system that is found. fortest must not call the compiler directly.
  - The project is the nearest directory, from the specified directory upwards, that contains `fpm.toml`, or a `CMakeLists.txt` that calls `project()`. A `CMakeLists.txt` without this call belongs to a project further up. If both files are found in the same directory, fpm must be used. The command must show the build system and the directory of the project.
  - **`fpm.toml` is found**: the command must run `fpm test fortest_main --runner "echo fortest-executable:"`. This only builds, and shows the location of the executable as `fortest-executable: <path>`. The command must then start that executable directly, in the directory of the project. If the build fails, this line is not shown and the exit code of fpm is 1. If fpm fails, or if there is not exactly one such line with an existing file, the exit code of the command must be 2.
  - **`CMakeLists.txt` is found**: the command must run `cmake --build <build directory>`, then the checks of COMMAND-10 and COMMAND-11, and then `ctest --output-on-failure --no-tests=error --timeout <seconds>` in the build directory.
- **COMMAND-3** If the build fails, the command must show its output, and the exit code must be 2. It must not run the result of a previous build.
- **COMMAND-4** If no build system is found, the command must show how to use `fortest generate`, and the exit code must be 2.
- **COMMAND-5** `--compiler` and `--flag` must be passed to fpm. With CMake, the command must show that they are not available, and the exit code must be 2, because they are determined at configuration time.
- **COMMAND-6** When `--timeout seconds` has passed, the command must stop the run including its child processes, and end with exit code 1. The same applies if the test that timed out is an `x_fail` test. The default must be 300 seconds, and the build time must not be included. The number of tests and the file of `--report` are not produced, and the command must say so.
  - With fpm, the command must start the main program in a new process group and stop the whole group. It must pass a temporary directory with `--work-directory`, and delete it at the end.
  - With CMake, CTest stops the run including its child processes. `--timeout` is the limit for each test of CTest, and the property `TIMEOUT` of a test takes precedence. Since `fortest_main` is registered as one test, it is the limit for all tests of fortest.
  - The test that was running is known from the output of RUN-12.
  - If the command itself is interrupted by Ctrl+C or is asked to terminate, it must stop the running program in the same way, and end with exit code 130. This also applies during the build.
- **COMMAND-7** With fpm, the command must return the exit code of the main program unchanged. With CMake, it must return 1 if `ctest` fails. The command must return 0 only if the main program or `ctest` has run to its end and succeeded. With fpm, the command must therefore check that the main program has written the file of `--report`, which it does only at its end. If the user has not given `--report`, the command must use a temporary file. If the file is missing although the exit code is 0, the exit code must be 2. An example is a test that calls `stop` with `--no-isolation`.
- **COMMAND-8** `--filter`, `--list`, `--report`, `--no-isolation`, and `--no-color` must be passed to the main program with fpm. They are not available with CMake, so the command must show how to start the executable directly, and the exit code must be 2. A relative path of `--report` refers to the current directory of the command. An existing file must be deleted before the build, for the same reason as in RUN-14. If something other than a regular file exists at this path, such as a symbolic link, a device, or a directory, the exit code must be 2 before the build, and nothing must be deleted. The path itself must be examined, not the target of a link. The main program cannot make this distinction in standard Fortran, so the README must advise against such a path when it is started directly.
- **COMMAND-9** Arguments must be handled as follows.
  - Individual files and patterns are not accepted. If one is given, or more than one directory, the command must refer to `--filter`, and the exit code must be 2. The directory `generate` must be written as `./generate`.
  - `--build-dir` must be the build directory of CMake. The default must be `build` in the directory of the project. A relative path that is given refers to the current directory of the command. If the directory has not been configured, the command must show how to do this, and the exit code must be 2. If `--build-dir` is given with fpm, the exit code must be 2.
  - `-v` must show the commands that are executed. `--version` must show `fortest` and its version, and end with exit code 0.
  - All combinations of arguments must be checked before a file is written or a program is started.
- **COMMAND-10** With CMake, the command must obtain the list of tests with `ctest --show-only=json-v1` before running them, and must check that the `command` of a test contains the executable of `fortest_main`. Otherwise, it must show how to write `add_test`, and the exit code must be 2. `--no-tests=error` alone does not notice this if other tests are registered. The executable is recognized by its file name `fortest_main` or `fortest_main.exe`. A test with a property that prevents its execution or changes the meaning of its exit code (`DISABLED`, `WILL_FAIL`, `SKIP_RETURN_CODE`, `SKIP_REGULAR_EXPRESSION`, or `PASS_REGULAR_EXPRESSION`) must not count, because a failure could be reported as a success. The same applies to a test whose `command` contains `--list` or `--no-isolation`, because the tests are then not run, or their abnormal termination is not detected.
- **COMMAND-11** Before the tests are run, the output of `--list` of the main program must be compared with the names of the tests that were found, including their order. If they differ, the command must advise the user to check which file is built, and the exit code must be 2. Otherwise, other tests could be run and succeed, for example if `fortest test/unit` writes a main program but the build uses the one in `test`. The time limit of `--timeout` also applies to this check, but the exit code is then 2. With CMake, the `command` of COMMAND-10 must be used, in the working directory and with the environment variables (`WORKING_DIRECTORY` and `ENVIRONMENT`) of the test. If several tests contain the executable, one of them must have the same names.
- **COMMAND-12** The warnings of the generation must be shown before the build, and once more at the end, because they are easily overlooked among the output of the build and of the tests.

## Compatibility (COMPAT)

- **COMPAT-1** The module name `fortest_assertions`, the fpm package name `fortest-assertions`, and the CMake alias `fortest::assertions` must not change.
- **COMPAT-2** `assert_equal`, `assert_array_equal`, `assert_true`, `assert_false`, `print_summary`, and `reset_stats` must be callable with the arguments of version 0.1.0.
- **COMPAT-3** Test files must run with the new `fortest` without being rewritten. Results may change only in the cases listed in [`CHANGELOG.md`](../../CHANGELOG.md).
