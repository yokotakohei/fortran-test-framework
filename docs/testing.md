# Testing fortest

This document describes how fortest itself is tested. The behavior is specified in [`docs/spec/fortest.md`](spec/fortest.md), and the numbers below refer to it.

## Principles

- **The tests must confirm that failures are always reported as failures.** This is more important than confirming that passing tests pass.
- fortest must not be tested only by fortest itself. A defect in its summary would also hide the failures of its own tests.
- Success must be judged from outside: pytest starts real executables, and examines the exit code and the content of the `--report` file.

## Required cases

The following cases must be tested with real executables.

| Case | Required result | Item |
|---|---|---|
| A passing assertion, then a failing one | `FAIL` | RESULT-1 |
| A failing assertion, then a passing one | `FAIL` | RESULT-1 |
| `error stop` after a passing assertion | `ERROR` | RESULT-4 |
| `stop` before any assertion | `ERROR` | RESULT-4 |
| A segmentation fault after a passing assertion | `ERROR` | RESULT-4 |
| Another test follows abnormal termination | The following test is also executed | RESULT-5 |
| The last test terminates abnormally | `ERROR`, and the counts are complete | RESULT-5, RUN-2 |
| All tests terminate abnormally | All are `ERROR` | RESULT-5, RUN-2 |
| An `error_stop` test stops with the expected code | `PASS` | RESULT-9 |
| An `error_stop` test stops with a different code | `FAIL` | RESULT-9 |
| An `error_stop` test ends with a runtime error, including `allocate` without enough memory, or a signal | `ERROR`, also if `code` matches | RESULT-10 |
| `message` is contained only in the text of the runtime library, such as the name of a procedure in a backtrace | `FAIL` | RESULT-9 |
| An `error_stop` test stops after a failed assertion | `FAIL` | RESULT-8 |
| An `error_stop` test runs to its end | `FAIL` | RESULT-8 |
| An `error_stop` test contains an infinite loop | The whole run fails after the timeout | COMMAND-6 |
| No assertion | `FAIL` | RESULT-3 |
| An `x_fail` test fails, or terminates abnormally | `X_FAIL`, exit code 0 | DIRECTIVE-9, RUN-1 |
| An `x_fail` test passes | `X_PASS`, exit code 1 | RESULT-6 |
| An `x_fail` test whose condition does not hold for the compiler | The same as without the directive | DIRECTIVE-5 |
| A test writes `[PASS]` or `[FAIL]` to the standard output | The result is not affected | RESULT-1 |
| A test writes a large output, or ends without a line break | The result is not affected | RESULT-1 |
| Tests with the same name in two modules | Both are executed correctly | GENERATE-6 |
| The path of the executable contains blanks | It works | RUN-10 |
| Two runs at the same time | They do not affect each other | RUN-9 |

These cases must be executed with a main program that is written by hand, and once more with a generated one, except for the timeout.

## Display

The following cases must be tested in addition.

| Case | Required result | Item |
|---|---|---|
| The name of a failed assertion is empty, very long, or looks like a record, such as `end 1 1 0` | The result and the counts are not affected | RESULT-15 |
| More than 10 assertions of a test fail | All are counted, and 10 names are shown | RESULT-15 |
| A test with fewer failures follows one with many | Only its own names are shown | RESULT-15 |

- The whole standard output must be compared with the required one, with child processes and with `--no-isolation`. Searching for single texts does not notice a heading at the wrong place or a missing test.
- The number of executions of a test must be counted by the headings before `Results`, because the results at the end contain the same names.
- The heading must be a line of its own if the output of the previous test does not end with a line break, also if that test ran in another process.
- The heading must be shown for a test that is killed. This notices a missing `flush`.
- The output of a main program that calls the assertions itself must be compared as a whole, because it must not be indented.

## Arrays

- `assert_array_equal` must be tested with every combination of type and number of dimensions, because each one is a procedure of its own: equal arrays, different values, and different shapes.
- The dimensions must have different lengths, so that exchanged subscripts are noticed. The required index must be calculated independently of the library.
- Arrays with millions of elements, including sections that are not contiguous, must be compared with a stack of 8 MB.

## Discovery and generation

- A test that is not found is not noticed by its user. For every form of source that cannot be read, the tests must therefore require an error or a warning with the file name and the line number.
- The number of registered tests must be compared with the number of procedures that is counted in another way than the discovery does.
- Generated programs must be compiled without warnings, and executed, with both gfortran and ifx.

## The fortest command

- The command must be tested with the real fpm and CMake, not with replacements. fpm must be tested with an old and a new version, because the command reads its output.
- For every way in which something else than the tests of the directory could be built or run, there must be a test that requires a nonzero exit code: a failed build with an executable of a previous build, a main program of another directory, or a registration in CTest that does not run the tests.
- After a timeout and an interruption, the tests must look for remaining processes and files.
- The tests must not use real devices. Special files are links and named pipes in a temporary directory, because a defect could delete a device if the tests run as root.

## Examples and README

- The projects in `examples` must be built and run by `fortest`, and by their build systems alone. They download a published version of the library, so the tests use copies that refer to the library of the checkout.
- All files and commands of the README must be executed, and the outputs that it shows must be compared with the real ones.

## Running the tests

The tests need gfortran or ifx, fpm, CMake, and the Python packages `pytest` and `setuptools`. On Windows, they also need Ninja. The compiler is chosen with the environment variable `FC`.

```bash
pip install pytest setuptools -e fortest/
cd fortest
python -m pytest -rsx
```

The environment variable `NO_COLOR` must not be set, because some tests examine the colors.
