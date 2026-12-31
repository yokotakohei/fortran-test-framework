"""
Tests of the assertion library (ASSERT-1 to ASSERT-15).

The compiler is taken from the environment variable FC (default: gfortran).
"""

# All cases are compiled into one program, which executes the single case given as
# its argument. Each case is therefore judged from outside, by the counts and the
# exit code of its own process, while the compiler runs only once per set of
# optimization flags.

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest
from projects import LIBRARY_SOURCES

# Compiler under test.
COMPILER: str = os.environ.get("FC", "gfortran")

# Flags that report every warning and code outside the standard. The library must
# also compile in projects that build everything as Fortran 2008.
WARNING_FLAGS: dict[str, list[list[str]]] = {
    "gfortran": [["-std=f2018", "-Wall", "-Wextra"], ["-std=f2008", "-Wall", "-Wextra"]],
    "ifx": [["-stand", "f18", "-warn", "all"]],
}

# The second set lets the compiler assume that NaN and infinity do not occur.
# For ifx, this is already the default behavior of -O2.
OPTIMIZATION_FLAGS: dict[str, list[list[str]]] = {
    "gfortran": [["-O0"], ["-O2", "-ffast-math"]],
    "ifx": [["-O0"], ["-O2"]],
}

# Upper limit for one compilation or execution.
COMMAND_TIMEOUT_SECONDS: int = 120


@dataclass(frozen=True)
class Case:
    """
    One assertion and its required result.

    Attributes
    ----------
    name : str
        Unique name, which starts with the number in the specification
    statement : str
        Fortran statements that execute the assertion
    passes : bool
        Whether the assertion must pass
    shows : tuple[str, ...]
        Texts that must appear in the output
    hides : tuple[str, ...]
        Texts that must not appear in the output
    """
    name: str
    statement: str
    passes: bool
    shows: tuple[str, ...] = ()
    hides: tuple[str, ...] = ()


def create_type_cases() -> list[Case]:
    """
    Create the cases that are the same for every supported type.

    Returns
    -------
    list[Case]
        Equal and different scalars and arrays of each type
    """
    # Two different values of each type, and how each of them is shown.
    one32, two32 = "1.00000000E+000", "2.00000000E+000"
    one64, two64 = "1.0000000000000000E+000", "2.0000000000000000E+000"
    values: dict[str, tuple[str, str, str, str]] = {
        "int8": ("1_int8", "2_int8", "1", "2"),
        "int16": ("1_int16", "2_int16", "1", "2"),
        "int32": ("1_int32", "2_int32", "1", "2"),
        "int64": ("1_int64", "9223372036854775807_int64", "1", "9223372036854775807"),
        "real32": ("1.0_real32", "2.0_real32", one32, two32),
        "real64": ("1.0_real64", "2.0_real64", one64, two64),
        "complex32": (
            "(1.0_real32, 1.0_real32)", "(1.0_real32, 2.0_real32)",
            f"({one32}, {one32})", f"({one32}, {two32})",
        ),
        "complex64": (
            "(1.0_real64, 1.0_real64)", "(2.0_real64, 1.0_real64)",
            f"({one64}, {one64})", f"({two64}, {one64})",
        ),
        "logical": (".true.", ".false.", "TRUE", "FALSE"),
        "character": ('"a"', '"b"', '"a" (length 1)', '"b" (length 1)'),
    }

    cases: list[Case] = []
    for type_name, (first, second, shown_first, shown_second) in values.items():
        # The first value is always the actual one, so that exchanged values are noticed.
        shown_values = f"expected = {shown_second} vs actual = {shown_first}"

        # Scalars.
        cases += [
            Case(f"1_{type_name}_equal", f'call assert_equal({first}, {first}, "t")', True),
            Case(
                f"1_{type_name}_different",
                f'call assert_equal({first}, {second}, "t")',
                False,
                (shown_values,),
            ),
        ]
        # Arrays. The mismatches are the second and the third of three elements.
        cases += [
            Case(
                f"2_{type_name}_equal",
                f'call assert_array_equal([{first}, {second}], [{first}, {second}], "t")',
                True,
            ),
            Case(
                f"10_{type_name}_different",
                f"call assert_array_equal([{first}, {first}, {first}], "
                f'[{first}, {second}, {second}], "t")',
                False,
                (f"index 2: {shown_values} (2 of 3 elements differ)",),
            ),
            Case(
                f"3_{type_name}_sizes",
                f'call assert_array_equal([{first}, {first}, {first}], [{first}, {first}], "t")',
                False,
                ("expected = 2 vs actual = 3",),
            ),
            Case(
                f"3_{type_name}_empty",
                f"call assert_array_equal(pack([{first}], .false.), "
                f'pack([{second}], .false.), "t")',
                True,
            ),
        ]
    return cases


def create_real_cases() -> list[Case]:
    """
    Create the cases of real and complex numbers for both kinds.

    Returns
    -------
    list[Case]
        Cases of tolerances, NaN, infinity, and the shown digits
    """
    cases: list[Case] = []
    for kind, default, close, digits in [
        # kind, default tolerance, value next to 1, digits that show it
        ("real32", "1.0e-6", "1.00000012", "1.00000012E+000"),
        ("real64", "1.0e-12", "1.0000000000000002", "1.0000000000000002E+000"),
    ]:
        one = f"1.0_{kind}"
        # Values that the program sets at run time (see create_program).
        nan, inf = f"nan_{kind}", f"infinity_{kind}"

        def add(name: str, arguments: str, passes: bool, *shows: str) -> None:
            """
            Add a scalar case and the array case with the same elements.
            """
            actual, expected, *options = arguments.split("; ")
            tail = "".join(f", {option}" for option in options)
            cases.append(Case(
                f"{name}_{kind}", f'call assert_equal({actual}, {expected}, "t"{tail})', passes, shows
            ))
            cases.append(Case(
                f"{name}_{kind}_array",
                f'call assert_array_equal([{actual}], [{expected}], "t"{tail})',
                passes,
                shows,
            ))

        # ASSERT-4 The limit is included. All values are exact in binary.
        add("4_zero_tol_same", f"{one}; {one}; tol=0.0_{kind}", True)
        add("4_zero_tol_close", f"{close}_{kind}; {one}; tol=0.0_{kind}", False)
        add("4_at_tol", f"1.5_{kind}; {one}; tol=0.5_{kind}", True)
        add("4_over_tol", f"1.75_{kind}; {one}; tol=0.5_{kind}", False)
        add("4_at_rtol", f"6.0_{kind}; 4.0_{kind}; rtol=0.5_{kind}", True)
        add("4_over_rtol", f"6.5_{kind}; 4.0_{kind}; rtol=0.5_{kind}", False)
        add("4_rtol_uses_expected", f"4.0_{kind}; -6.0_{kind}; rtol=1.0_{kind}", False)
        add("4_rtol_negative_expected", f"-6.0_{kind}; -4.0_{kind}; rtol=0.5_{kind}", True)
        # The larger of the two limits is used, whichever it is.
        add("4_tol_is_larger", f"6.0_{kind}; 4.0_{kind}; tol=2.0_{kind}; rtol=0.25_{kind}", True)
        add("4_rtol_is_larger", f"6.0_{kind}; 4.0_{kind}; tol=1.0_{kind}; rtol=0.5_{kind}", True)

        # ASSERT-5 Default tolerances.
        add("5_within_default", f"0.5_{kind} * {default}_{kind}; 0.0_{kind}", True)
        add("5_outside_default", f"2.0_{kind} * {default}_{kind}; 0.0_{kind}", False)
        add("5_rtol_only", f"0.5_{kind} * {default}_{kind}; 0.0_{kind}; rtol=0.5_{kind}", False)
        add("5_tol_only", f"1.0e10_{kind}; 1.1e10_{kind}; tol=1.0_{kind}", False)

        # ASSERT-6 NaN is never equal, whatever the tolerance.
        add("6_nan_actual", f"{nan}; {one}", False, "NaN")
        add("6_nan_expected", f"{one}; {nan}", False, "NaN")
        add("6_nan_both", f"{nan}; {nan}", False, "NaN")
        add("6_nan_huge_tol", f"{nan}; {one}; tol=huge({one})", False)

        # ASSERT-7 Infinity.
        add("7_same_sign", f"{inf}; {inf}", True)
        add("7_same_sign_negative", f"-{inf}; -{inf}", True)
        add("7_opposite_sign", f"{inf}; -{inf}; tol=huge({one})", False)
        add("7_infinity_actual", f"{inf}; {one}; tol=huge({one})", False, "Infinity")
        add("7_infinity_expected", f"{one}; {inf}; rtol=0.5_{kind}", False, "Infinity")

        # ASSERT-8 Each part of a complex number is compared by itself.
        def part(real_part: str, imaginary_part: str) -> str:
            """
            Create a complex number.
            """
            return f"cmplx({real_part}, {imaginary_part}, {kind})"

        add("8_both_at_tol", f"{part('1.5', '1.5')}; {part('1.0', '1.0')}; tol=0.5_{kind}", True)
        add("8_real_over", f"{part('1.75', '1.0')}; {part('1.0', '1.0')}; tol=0.5_{kind}", False)
        add("8_imaginary_over", f"{part('1.0', '1.75')}; {part('1.0', '1.0')}; tol=0.5_{kind}", False)
        add("8_rtol_per_part", f"{part('100.0', '2.0')}; {part('100.0', '1.0')}; rtol=0.5_{kind}", False)
        add("6_nan_real_part", f"{part(nan, '1.0')}; {part('5.0', '1.0')}", False, "NaN")
        add("6_nan_imaginary_part", f"{part('1.0', nan)}; {part('1.0', '5.0')}", False, "NaN")
        add("7_infinite_part", f"{part(inf, '1.0')}; {part(inf, '1.0')}", True)

        # ASSERT-11 Neighboring values are shown differently.
        add("11_digits", f"{close}_{kind}; {one}; tol=0.0_{kind}", False, digits)

        # ASSERT-14 Invalid tolerances fail even if the values are equal.
        for option, label in [("tol", ": tol = "), ("rtol", ", rtol = ")]:
            for value_name, value, shown in [
                ("negative", f"-1.0_{kind}", "-1.0"),
                ("nan", nan, "NaN"),
                ("infinite", inf, "Infinity"),
                ("negative_infinite", f"-{inf}", "-Infinity"),
            ]:
                add(
                    f"14_{value_name}_{option}", f"{one}; {one}; {option}={value}", False,
                    "Invalid tolerance", f"{label}{shown}",
                )
        add("14_complex", f"{part('1.0', '1.0')}; {part('1.0', '1.0')}; tol=-1.0_{kind}", False, "tolerance")
        cases.append(Case(
            f"14_empty_array_{kind}",
            f'call assert_array_equal([real({kind}) ::], [real({kind}) ::], "t", tol=-1.0_{kind})',
            False,
            ("tolerance",),
        ))
        # Only the invalid tolerance is shown, not the difference of the sizes.
        cases.append(Case(
            f"14_different_sizes_{kind}",
            f'call assert_array_equal([{one}, {one}], [{one}], "t", tol=-1.0_{kind})',
            False,
            ("tolerance",),
            hides=("sizes",),
        ))

        # ASSERT-12 assert_nan.
        cases += [
            Case(f"12_nan_{kind}", f'call assert_nan({nan}, "t")', True),
            Case(f"12_number_{kind}", f'call assert_nan({one}, "t")', False, ("expected = NaN vs actual = 1.0",)),
            Case(f"12_infinity_{kind}", f'call assert_nan({inf}, "t")', False, ("Infinity",)),
        ]
    return cases


# Cases that do not depend on a kind.
OTHER_CASES: list[Case] = [
    # ASSERT-9 Strings.
    Case("9_shorter", 'call assert_equal("a", "a  ", "t")', False,
         ('expected = "a  " (length 3)', 'actual = "a" (length 1)')),
    Case("9_longer", 'call assert_equal("a  ", "a", "t")', False,
         ('expected = "a" (length 1)', 'actual = "a  " (length 3)')),
    Case("9_same_blanks", 'call assert_equal("a  ", "a  ", "t")', True),
    Case("9_empty", 'call assert_equal("", "", "t")', True),
    Case("9_empty_and_blank", 'call assert_equal("", " ", "t")', False, ("(length 0)", "(length 1)")),
    Case("9_array", 'call assert_array_equal(["a", "b"], ["a ", "b "], "t")', False,
         ("index 1:", '"a " (length 2)', "2 of 2 elements differ")),
    # Long strings must not be truncated.
    Case("9_long_array", 'call assert_array_equal([repeat("a", 500)], [repeat("b", 500)], "t")', False,
         ('"' + "b" * 500 + '"',)),
    # ASSERT-10 The index is counted from 1, also for a section.
    Case("10_section", 'call assert_array_equal(numbers(3:5), [3, 4, 9], "t")', False,
         ("index 3:", "expected = 9 vs actual = 5", "1 of 3 elements differ")),
    Case("10_large", "call assert_array_equal(large, large, \"t\")", True),
    # ASSERT-13 Conditions.
    Case("13_true", 'call assert_true(.true., "t")', True),
    Case("13_not_true", 'call assert_true(.false., "t")', False, ("Expected TRUE, got FALSE",)),
    Case("13_false", 'call assert_false(.false., "t")', True),
    Case("13_not_false", 'call assert_false(.true., "t")', False, ("Expected FALSE, got TRUE",)),
    # The arguments may be given by name.
    Case("0_keywords", 'call assert_equal(actual=1.0, expected=1.0, test_name="t", tol=0.0)', True),
]

CASES: list[Case] = create_type_cases() + create_real_cases() + OTHER_CASES


def create_program(cases: list[Case]) -> str:
    """
    Create the program that executes the case given as its argument.

    Parameters
    ----------
    cases : list[Case]
        Cases to include

    Returns
    -------
    str
        Source code
    """
    # Each case has its own procedure, so that the compiler can handle many cases.
    branches: str = "".join(
        f'    case ("{case.name}")\n        call case_{number}()\n'
        for number, case in enumerate(cases)
    )
    procedures: str = "".join(
        f"\n    subroutine case_{number}()\n"
        # Break the line after the first arguments to respect the line length.
        f"        {case.statement.replace(', ', ', &' + chr(10) + '            ')}\n"
        f"    end subroutine\n"
        for number, case in enumerate(cases)
    )
    return f"""program assertion_cases
    use, intrinsic :: iso_fortran_env
    use, intrinsic :: ieee_arithmetic
    use fortest_assertions
    implicit none

    character(len=100) :: case_name
    character(len=100) :: summary_mode
    integer, allocatable :: large(:)
    integer :: numbers(5) = [1, 2, 3, 4, 5]
    ! These are volatile, so that the compiler cannot evaluate them in advance.
    real(real32), volatile :: nan_real32
    real(real64), volatile :: nan_real64
    real(real32), volatile :: infinity_real32
    real(real64), volatile :: infinity_real64

    ! Read the arguments.
    call get_command_argument(1, case_name)
    call get_command_argument(2, summary_mode)

    ! Prepare the special values and an array larger than the usual stack.
    nan_real32 = ieee_value(1.0_real32, ieee_quiet_nan)
    nan_real64 = ieee_value(1.0_real64, ieee_quiet_nan)
    infinity_real32 = ieee_value(1.0_real32, ieee_positive_inf)
    infinity_real64 = ieee_value(1.0_real64, ieee_positive_inf)
    allocate (large(5000000), source=1)

    ! Execute the case.
    select case (case_name)
{branches}    case ("none")
        continue
    case ("reset")
        call assert_true(.false., "before reset")
        call reset_stats()
        call assert_true(.true., "after reset")
    case ("mixed")
        call assert_true(.false., "first")
        call assert_true(.true., "second")
        call assert_true(.false., "third")
    case default
        error stop 99
    end select

    ! Show the counts.
    if (summary_mode == "continue") then
        call print_summary(stop_on_failure=.false.)
        print "(A)", "returned"
    else
        call print_summary()
        print "(A)", "returned"
    end if

contains
{procedures}
end program
"""


def run_command(command: list[str], directory: Path) -> subprocess.CompletedProcess[str]:
    """
    Run a command and capture its outputs.

    Parameters
    ----------
    command : list[str]
        Command and its arguments
    directory : Path
        Working directory

    Returns
    -------
    subprocess.CompletedProcess[str]
        Result with standard output and error
    """
    return subprocess.run(
        command, cwd=directory, capture_output=True, text=True, timeout=COMMAND_TIMEOUT_SECONDS
    )


@pytest.fixture(scope="module", params=OPTIMIZATION_FLAGS[COMPILER], ids=" ".join)
def executable(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """
    Build the program with one set of optimization flags.
    """
    # Write the program.
    directory: Path = tmp_path_factory.mktemp("assertions")
    source: Path = directory / "assertion_cases.f90"
    source.write_text(create_program(CASES))

    # Build it together with the library.
    result: Path = directory / "assertion_cases.exe"
    completed = run_command(
        [COMPILER, *request.param, *map(str, LIBRARY_SOURCES), str(source), "-o", str(result)], directory
    )
    if completed.returncode != 0:
        raise RuntimeError(f"The program was not built:\n{completed.stdout}{completed.stderr}")
    return result


def execute(executable: Path, *arguments: str) -> tuple[int, str, str]:
    """
    Execute one case.

    Parameters
    ----------
    executable : Path
        Program that contains the cases
    *arguments : str
        Name of the case, and optionally the mode of the summary

    Returns
    -------
    tuple[int, str, str]
        Exit code, standard output without ANSI colors, and standard error
    """
    # Execute it in the directory of the executable.
    completed = run_command([str(executable), *arguments], executable.parent)

    # Remove the colors, so that the output can be searched as plain text.
    return completed.returncode, re.sub(r"\x1b\[[0-9;]*m", "", completed.stdout), completed.stderr


def check_counts(output: str, passed: int, failed: int) -> None:
    """
    Check the counts printed by print_summary.

    Parameters
    ----------
    output : str
        Standard output of the program
    passed : int
        Required number of passed assertions
    failed : int
        Required number of failed assertions
    """
    # Compare the whole block, so that no other line is mistaken for a count.
    counts = re.search(r"^Total tests: (\d+)\n\[PASS\] +(\d+)\n\[FAIL\] +(\d+)\n=+$", output, re.M)
    assert counts is not None, output
    assert [int(count) for count in counts.groups()] == [passed + failed, passed, failed], output


@pytest.mark.parametrize("case", CASES, ids=lambda case: f"ASSERT-{case.name}")
def test_assertion(executable: Path, case: Case) -> None:
    """
    ASSERT-1 to ASSERT-14 Each assertion gives the required result.
    """
    # Execute the assertion.
    exit_code, output, _ = execute(executable, case.name)

    # The assertion is counted once, as passed or as failed.
    check_counts(output, passed=int(case.passes), failed=int(not case.passes))
    assert exit_code == (0 if case.passes else 1)

    # The reason of a failure is shown.
    for text in case.shows:
        assert text in output
    for text in case.hides:
        assert text not in output


@pytest.mark.parametrize(
    ("case_name", "passed", "failed"), [("none", 0, 0), ("mixed", 1, 2), ("reset", 1, 0)]
)
def test_summary(executable: Path, case_name: str, passed: int, failed: int) -> None:
    """
    ASSERT-15 print_summary ends the program with exit code 1 after a failure.
    """
    # Execute several assertions and the summary.
    exit_code, output, error_output = execute(executable, case_name)

    # The counts are shown first.
    check_counts(output, passed, failed)

    # The program is ended only after a failure.
    assert exit_code == (1 if failed > 0 else 0)
    assert ("returned" in output) == (failed == 0)

    # The standard error is not used without a failure. STOP writes to it by itself.
    if failed == 0:
        assert error_output == ""


def test_output_without_runner(executable: Path) -> None:
    """
    RUN-15 A main program that calls the assertions itself shows them without indentation.
    """
    _, output, _ = execute(executable, "mixed")
    line: str = "=" * 50
    assert output == (
        "[FAIL] first\n       Expected TRUE, got FALSE\n[PASS] second\n[FAIL] third\n"
        f"       Expected TRUE, got FALSE\n\n{line}\nTotal tests: 3\n[PASS]    1\n[FAIL]    2\n{line}\n"
    )


def test_summary_returns_on_request(executable: Path) -> None:
    """
    ASSERT-15 print_summary returns with stop_on_failure=.false.
    """
    # Execute failing assertions and continue after the summary.
    exit_code, output, _ = execute(executable, "mixed", "continue")

    # The failures are counted, but the program runs to its end.
    check_counts(output, passed=1, failed=2)
    assert "returned" in output
    assert exit_code == 0


@pytest.mark.parametrize("flags", WARNING_FLAGS[COMPILER], ids=" ".join)
def test_library_has_no_warnings(tmp_path: Path, flags: list[str]) -> None:
    """
    The library conforms to the standard and compiles without warnings.
    """
    # Compile only the library with all warnings.
    completed = run_command([COMPILER, *flags, "-c", *map(str, LIBRARY_SOURCES)], tmp_path)

    # Any output is a warning or an error.
    assert completed.stdout + completed.stderr == ""
    assert completed.returncode == 0
