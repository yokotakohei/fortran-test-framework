"""
Reproduction of failures that fortest reports as success (defects A1 to A7).

Every test states the behavior required by docs/spec/fortest.md and judges it
from outside, by running real executables. The tests marked with
``known_defect`` fail in the current version. The marker is strict, so fixing a
defect without removing its marker makes the test suite fail.
"""

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

# Directory that contains the Python packages of this checkout.
PYTHON_ROOT: Path = Path(__file__).resolve().parents[1]

# Sources of the public assertion library, in the order of compilation.
ASSERTION_SOURCES: list[Path] = [
    PYTHON_ROOT.parent / "fortran" / "src" / "module_fortest_assertions.f90",
]

# Upper limit for one external command. The current version of fortest stops a
# test after 30 seconds, so this must be longer.
COMMAND_TIMEOUT_SECONDS: int = 120


@dataclass(frozen=True)
class AssertionCounts:
    """
    Counts printed by ``print_summary``.

    Attributes
    ----------
    total : int
        Number of executed assertions
    failed : int
        Number of failed assertions
    """
    total: int
    failed: int


def known_defect(number: str, reason: str) -> pytest.MarkDecorator:
    """
    Mark a test that reproduces a defect of the current version.

    Only a failed ``assert`` counts as the reproduction. Any other exception,
    such as a missing compiler, is reported as an ordinary failure.

    Parameters
    ----------
    number : str
        Number of the defect, such as "A1"
    reason : str
        What the current version does wrong

    Returns
    -------
    pytest.MarkDecorator
        Strict xfail marker
    """
    return pytest.mark.xfail(
        strict=True,
        raises=AssertionError,
        reason=f"{number}: {reason}",
    )


def run_command(command: list[str], directory: Path) -> tuple[int, str]:
    """
    Run a command and return its exit code and output.

    Parameters
    ----------
    command : list[str]
        Command and its arguments
    directory : Path
        Working directory

    Returns
    -------
    tuple[int, str]
        Exit code, and standard output and error without ANSI colors
    """
    # Use the packages of this checkout even if another version is installed.
    environment: dict[str, str] = {**os.environ, "PYTHONPATH": str(PYTHON_ROOT)}

    # Merge the outputs, so that messages keep their order.
    completed = subprocess.run(
        command,
        cwd=directory,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
    )

    # Remove the colors, so that the output can be searched as plain text.
    return completed.returncode, re.sub(r"\x1b\[[0-9;]*m", "", completed.stdout)


def run_fortest(directory: Path, procedure: str) -> int:
    """
    Run the fortest command on a project that has a single test.

    Parameters
    ----------
    directory : Path
        Empty directory in which the project is created
    procedure : str
        Source code of the test procedure, including its directives

    Returns
    -------
    int
        Exit code of the fortest command

    Raises
    ------
    RuntimeError
        If the test was not built or not counted, so that the exit code says
        nothing about the behavior of the test
    """
    # Create the project.
    test_directory: Path = directory / "test"
    test_directory.mkdir()
    (test_directory / "test_sample.f90").write_text(
        "module test_sample\n"
        "    use fortest_assertions\n"
        "    implicit none\n"
        "contains\n"
        f"{procedure}\n"
        "end module test_sample\n"
    )

    # Run it as a user does.
    exit_code, output = run_command(
        [sys.executable, "-m", "fortest_cli.main", "test"], directory
    )
    print(output)

    # Reject results that do not come from an execution of the test.
    if "Compilation failed" in output:
        raise RuntimeError(f"The test project was not built:\n{output}")
    if re.search(r"^Total tests: 1$", output, re.MULTILINE) is None:
        raise RuntimeError(f"fortest did not count exactly one test:\n{output}")

    return exit_code


def count_assertions(directory: Path, declarations: str, statements: str) -> AssertionCounts:
    """
    Run assertions in a small program that uses only the Fortran library.

    Parameters
    ----------
    directory : Path
        Directory for the source and the executable
    declarations : str
        Declarations of the program
    statements : str
        Statements that execute the assertions

    Returns
    -------
    AssertionCounts
        Counts reported by the library

    Raises
    ------
    RuntimeError
        If the program was not built or did not print the counts
    """
    # Write the program.
    program_file: Path = directory / "main.f90"
    program_file.write_text(
        "program main\n"
        "    use, intrinsic :: iso_fortran_env, only : real32, real64\n"
        "    use, intrinsic :: ieee_arithmetic, only : ieee_value, ieee_quiet_nan\n"
        "    use fortest_assertions\n"
        "    implicit none\n"
        f"{declarations}\n"
        f"{statements}\n"
        "    call print_summary()\n"
        "end program main\n"
    )

    # Build it with the sources of the library.
    executable: Path = directory / "main.exe"
    sources: list[str] = [str(source) for source in ASSERTION_SOURCES]
    exit_code, output = run_command(
        ["gfortran", "-o", str(executable), *sources, str(program_file)], directory
    )
    if exit_code != 0:
        raise RuntimeError(f"The program was not built:\n{output}")

    # Run it. The exit code only tells that something failed, so the counts are used.
    _, output = run_command([str(executable)], directory)
    print(output)

    # Read the counts at the end of the output.
    total = re.search(r"^Total tests: (\d+)$", output, re.MULTILINE)
    failed = re.search(r"^\[FAIL\]\s+(\d+)$", output, re.MULTILINE)
    if total is None or failed is None:
        raise RuntimeError(f"The program did not print the counts:\n{output}")
    return AssertionCounts(total=int(total.group(1)), failed=int(failed.group(1)))


@pytest.fixture(autouse=True)
def require_gfortran() -> None:
    """
    Fail, instead of skipping, when gfortran is not available.
    """
    if shutil.which("gfortran") is None:
        pytest.fail("gfortran is required")


# Controls: the exit code does distinguish success from failure.


def test_passing_test_succeeds(tmp_path: Path) -> None:
    """
    A test whose only assertion passes is a success.
    """
    # Run a test with one passing assertion.
    exit_code = run_fortest(tmp_path, """
    subroutine test_passing()
        call assert_equal(1, 1, "passes")
    end subroutine
""")

    # The run must succeed.
    assert exit_code == 0


def test_failing_test_fails(tmp_path: Path) -> None:
    """
    A test whose only assertion fails is a failure.
    """
    # Run a test with one failing assertion.
    exit_code = run_fortest(tmp_path, """
    subroutine test_failing()
        call assert_equal(1, 2, "fails")
    end subroutine
""")

    # The run must fail.
    assert exit_code == 1


def test_expected_error_stop_succeeds(tmp_path: Path) -> None:
    """
    An error_stop test that stops with the expected code is a success.
    """
    # Run a test that stops with the expected code.
    exit_code = run_fortest(tmp_path, """
    !@error_stop code=3
    subroutine test_error_stop_expected()
        error stop 3
    end subroutine
""")

    # The expected error stop must be a success.
    assert exit_code == 0


def test_missing_error_stop_fails(tmp_path: Path) -> None:
    """
    An error_stop test that runs to the end is a failure.
    """
    # Run a test that never stops, although it is expected to.
    exit_code = run_fortest(tmp_path, """
    !@error_stop code=3
    subroutine test_error_stop_missing()
    end subroutine
""")

    # The missing error stop must be a failure.
    assert exit_code == 1


def test_different_arrays_are_counted_as_failure(tmp_path: Path) -> None:
    """
    The library counts an ordinary mismatch of arrays as a failure.
    """
    # Compare arrays that differ in the first element.
    counts = count_assertions(
        tmp_path,
        declarations="",
        statements='    call assert_array_equal([4.0, 1.0], [5.0, 1.0], "different")',
    )

    # The mismatch must be counted once.
    assert counts == AssertionCounts(total=1, failed=1)


def test_command_compiles_the_library(tmp_path: Path) -> None:
    """
    The fortest command can use the assertion library of this repository.
    """
    # Put the library where the command looks for modules. The command compiles only
    # one file of the library, so all modules must be in that file.
    source_directory: Path = tmp_path / "src"
    source_directory.mkdir()
    for source in ASSERTION_SOURCES:
        shutil.copy(source, source_directory)

    # Use an argument that the copy bundled with the command does not have. This
    # confirms that the file of this repository is used.
    exit_code = run_fortest(tmp_path, """
    subroutine test_new_assertion()
        call assert_equal(1.0, 1.5, "relative tolerance", rtol=0.5)
    end subroutine
""")

    # The test must be compiled and must pass.
    assert exit_code == 0


# Defects of the fortest command.


@known_defect("A1", "only the first assertion of a test is examined")
def test_a1_failure_after_passing_assertion(tmp_path: Path) -> None:
    """
    RESULT-1 A failed assertion after a passing one fails the test.
    """
    # Run a test in which only the second assertion fails.
    exit_code = run_fortest(tmp_path, """
    subroutine test_second_assertion_fails()
        call assert_equal(1, 1, "passes")
        call assert_equal(1, 2, "fails")
    end subroutine
""")

    # The second assertion must not be ignored.
    assert exit_code == 1


@known_defect("A2", "the exit code is ignored once an assertion has passed")
def test_a2_error_stop_after_passing_assertion(tmp_path: Path) -> None:
    """
    RESULT-4 An error stop after a passing assertion fails the test.
    """
    # Run a test that terminates abnormally after a passing assertion.
    exit_code = run_fortest(tmp_path, """
    subroutine test_stops_after_assertion()
        call assert_equal(1, 1, "passes")
        error stop 3
    end subroutine
""")

    # The passing assertion must not hide the abnormal termination.
    assert exit_code == 1


@known_defect("A3", "a test that does not reach its end is not detected")
def test_a3_stop_before_failing_assertion(tmp_path: Path) -> None:
    """
    RESULT-4 A stop with exit code 0 before a failing assertion fails the test.
    """
    # Run a test that stops normally before its end. It has a passing assertion, so
    # that it does not fail just because it has no assertion (A7).
    exit_code = run_fortest(tmp_path, """
    subroutine test_stops_before_assertion()
        logical :: is_stopping

        call assert_equal(1, 1, "passes")

        ! Stop through a variable, so that the compiler does not see unreachable code.
        is_stopping = .true.
        if (is_stopping) stop

        ! This assertion is never reached.
        call assert_equal(1, 2, "fails")
    end subroutine
""")

    # The unreached end must be a failure, even though the exit code of the test is 0.
    assert exit_code == 1


@known_defect("A4", "any nonzero exit code is accepted as the expected error stop")
@pytest.mark.parametrize(
    "directive",
    ["!@error_stop code=3", "!@error_stop", ""],
    ids=["code", "no_code", "name_only"],
)
def test_a4_runtime_error_in_error_stop_test(tmp_path: Path, directive: str) -> None:
    """
    RESULT-10 A runtime error is not an error stop, with or without a code.
    """
    # Run a test that fails to open a file before it reaches the error stop.
    exit_code = run_fortest(tmp_path, f"""
    {directive}
    subroutine test_error_stop_missing_file()
        integer :: unit

        ! The file does not exist, so the test ends here with a runtime error.
        open(newunit=unit, file="missing_file.txt", status="old")

        ! The expected error stop is never reached.
        error stop 3
    end subroutine
""")

    # The runtime error must not be accepted as the error stop.
    assert exit_code == 1


@known_defect("A4", "assertions in an error_stop test are not examined")
def test_a4_failed_assertion_in_error_stop_test(tmp_path: Path) -> None:
    """
    RESULT-8 A failed assertion before the expected error stop fails the test.
    """
    # Run a test in which an assertion fails before the expected error stop.
    exit_code = run_fortest(tmp_path, """
    !@error_stop code=3
    subroutine test_error_stop_failed_assertion()
        call assert_equal(1, 2, "fails")
        error stop 3
    end subroutine
""")

    # The error stop must not hide the failed assertion.
    assert exit_code == 1


@known_defect("A4", "a timeout is accepted as the expected error stop")
def test_a4_infinite_loop_in_error_stop_test(tmp_path: Path) -> None:
    """
    COMMAND-6 A timeout makes the whole run fail.
    """
    # Run a test that never reaches the error stop. This takes 30 seconds, the fixed
    # time limit of the current version.
    exit_code = run_fortest(tmp_path, """
    !@error_stop code=3
    subroutine test_error_stop_infinite_loop()
        logical, volatile :: is_running

        ! The variable is volatile, so that the loop is not optimized away.
        is_running = .true.
        do while (is_running)
        end do

        ! The expected error stop is never reached.
        error stop 3
    end subroutine
""")

    # The timeout must not be accepted as the error stop.
    assert exit_code == 1


@known_defect("A7", "a test without assertions is reported as success")
def test_a7_no_assertion(tmp_path: Path) -> None:
    """
    RESULT-3 A test that executes no assertion is a failure.
    """
    # Run a test that does nothing.
    exit_code = run_fortest(tmp_path, """
    subroutine test_without_assertion()
    end subroutine
""")

    # A test that checks nothing must not be a success.
    assert exit_code == 1


# Defects of the assertion library.


@pytest.mark.parametrize("value_type", ["real", "complex"])
@pytest.mark.parametrize("kind", ["real32", "real64"])
def test_a5_nan_in_array(tmp_path: Path, value_type: str, kind: str) -> None:
    """
    ASSERT-6 An array that contains NaN is not equal to the expected array.
    """
    # Compare arrays whose first elements are NaN and 5.
    counts = count_assertions(
        tmp_path,
        declarations=(
            f"    {value_type}({kind}) :: actual(2)\n"
            f"    {value_type}({kind}) :: expected(2)\n"
        ),
        statements=(
            "    ! Only the first elements differ.\n"
            "    actual = 1\n"
            f"    actual(1) = ieee_value(1.0_{kind}, ieee_quiet_nan)\n"
            "    expected = 1\n"
            "    expected(1) = 5\n"
            '    call assert_array_equal(actual, expected, "NaN")\n'
        ),
    )

    # NaN must be counted as a mismatch.
    assert counts == AssertionCounts(total=1, failed=1)


def test_a6_trailing_blanks(tmp_path: Path) -> None:
    """
    ASSERT-9 Strings that differ only in trailing blanks are not equal.
    """
    # Compare strings of different lengths that differ only in blanks.
    counts = count_assertions(
        tmp_path,
        declarations="",
        statements='    call assert_equal("a", "a  ", "trailing blanks")',
    )

    # The difference in length must be counted as a mismatch.
    assert counts == AssertionCounts(total=1, failed=1)
