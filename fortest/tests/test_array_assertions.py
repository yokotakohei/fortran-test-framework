"""
Tests of assert_array_equal for arrays of one to seven dimensions (ASSERT-2 to ASSERT-17).

The compiler is taken from the environment variable FC (default: gfortran).
"""

# One program executes all cases after another, and shows the counts of each case. The
# results are judged from outside. The required indices are calculated here from the shapes,
# independently of the library. Cases with large arrays have a process of their own.

import math
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pytest
from projects import LIBRARY_DIRECTORY, LIBRARY_SOURCES
from test_assertions import COMMAND_TIMEOUT_SECONDS, COMPILER, OPTIMIZATION_FLAGS, Case, create_real_cases

# Lengths of the dimensions. All are different, so that exchanged subscripts are noticed.
LENGTHS: list[int] = [3, 2, 5, 4, 7, 6, 8]
RANKS: range = range(1, len(LENGTHS) + 1)

# Size of the stack for all cases.
STACK_BYTES: int = 8 * 1024 * 1024


@dataclass(frozen=True)
class ElementType:
    """
    Type of the elements.

    Attributes
    ----------
    name : str
        Name in the cases
    declaration : str
        Type in Fortran
    first, second : str
        Two different values
    shown_first, shown_second : str
        The same values as they are shown
    """
    name: str
    declaration: str
    first: str
    second: str
    shown_first: str
    shown_second: str


ONE32, TWO32 = "1.00000000E+000", "2.00000000E+000"
ONE64, TWO64 = "1.0000000000000000E+000", "2.0000000000000000E+000"
TYPES: list[ElementType] = [
    *[ElementType(f"int{bits}", f"integer(int{bits})", f"1_int{bits}", f"2_int{bits}", "1", "2")
      for bits in [8, 16, 32, 64]],
    ElementType("real32", "real(real32)", "1.0_real32", "2.0_real32", ONE32, TWO32),
    ElementType("real64", "real(real64)", "1.0_real64", "2.0_real64", ONE64, TWO64),
    ElementType("complex32", "complex(real32)", "(1.0_real32, 1.0_real32)", "(1.0_real32, 2.0_real32)",
                f"({ONE32}, {ONE32})", f"({ONE32}, {TWO32})"),
    ElementType("complex64", "complex(real64)", "(1.0_real64, 1.0_real64)", "(1.0_real64, 2.0_real64)",
                f"({ONE64}, {ONE64})", f"({ONE64}, {TWO64})"),
    ElementType("logical", "logical", ".true.", ".false.", "TRUE", "FALSE"),
    ElementType("character", "character(len=2)", '"a "', '"b "', '"a " (length 2)', '"b " (length 2)'),
]


def show(numbers: tuple[int, ...]) -> str:
    """
    Get the form in which an index or a shape is shown.
    """
    return str(numbers[0]) if len(numbers) == 1 else f"({', '.join(map(str, numbers))})"


def get_index(position: int, shape: tuple[int, ...]) -> tuple[int, ...]:
    """
    Get the subscripts of the element with a position in array element order, counted from 0.
    """
    index: list[int] = []
    for length in shape:
        position, remainder = divmod(position, length)
        index.append(remainder + 1)
    return tuple(index)


def show_shapes(actual: tuple[int, ...], expected: tuple[int, ...]) -> str:
    """
    Get the message for different shapes.
    """
    noun: str = "sizes" if len(actual) == 1 else "shapes"
    return f"Array {noun} differ: expected = {show(expected)} vs actual = {show(actual)}"


@dataclass(frozen=True)
class Check:
    """
    Statements that execute one assertion, and the required result.

    Attributes
    ----------
    name : str
        Unique name
    statements : list[str]
        Fortran statements
    message : str | None
        Complete reason of the failure, or None if the assertion must pass
    texts : tuple[str, ...]
        Texts of the reason, if it is not compared completely. The assertion must fail
    """
    name: str
    statements: list[str]
    message: str | None = None
    texts: tuple[str, ...] = ()


def create_group(element: ElementType, rank: int) -> tuple[list[str], list[str], list[Check]]:
    """
    Create the checks of one type and one number of dimensions.

    Returns
    -------
    tuple[list[str], list[str], list[Check]]
        Declarations of the arrays, statements that prepare them, and the checks that use them
    """
    shape: tuple[int, ...] = tuple(LENGTHS[:rank])
    size: int = math.prod(shape)
    colons: str = ", ".join([":"] * rank)
    lengths: str = ", ".join(map(str, shape))
    declarations: list[str] = [
        f"{element.declaration}, allocatable :: actual({colons})",
        f"{element.declaration}, allocatable :: expected({colons})",
    ]
    start: list[str] = [
        f"allocate (actual({lengths}), expected({lengths}))",
        f"actual = {element.first}",
        f"expected = {element.first}",
    ]
    call: str = 'call assert_array_equal(actual, expected, "t")'
    prefix: str = f"{element.name}_{rank}"
    checks: list[Check] = [Check(f"{prefix}_equal", [call])]

    def add_mismatch(name: str, positions: list[int]) -> None:
        """
        Add a check in which the expected elements at some positions are different.
        """
        elements: list[str] = [
            f"expected({', '.join(map(str, get_index(position, shape)))})" for position in positions
        ]
        checks.append(Check(
            f"{prefix}_{name}",
            [*(f"{text} = {element.second}" for text in elements), call,
             *(f"{text} = {element.first}" for text in elements)],
            f"Arrays differ at index {show(get_index(min(positions), shape))}: expected = {element.shown_second}"
            f" vs actual = {element.shown_first} ({len(positions)} of {size} elements differ)",
        ))

    # One mismatch at each end and inside, where all subscripts are different from those at the ends.
    middle: int = size // 2 + shape[0] // 2
    add_mismatch("first", [0])
    add_mismatch("last", [size - 1])
    add_mismatch("middle", [middle])

    # Two mismatches whose order would be exchanged if the last subscript changed fastest.
    add_mismatch("two", [shape[0] - 1, shape[0]] if rank > 1 else [1, 2])
    add_mismatch("many", sorted({size - 1, middle, 1}, reverse=True))

    # Only one dimension is different. One element more or less must both be noticed.
    for dimension in range(rank):
        for change in [-1, 1]:
            other: tuple[int, ...] = tuple(
                length + change * (number == dimension) for number, length in enumerate(shape)
            )
            checks.append(Check(
                f"{prefix}_shape_{dimension + 1}_{'less' if change < 0 else 'more'}",
                [f"call assert_array_equal(actual, reshape([{element.declaration} ::], "
                 f"[{', '.join(map(str, other))}], pad=[{element.first}]), \"t\")"],
                show_shapes(shape, other),
            ))
    return declarations, start, checks


def add_dimensions(case: Case, rank: int) -> Check:
    """
    Convert a case with arrays of one element to more dimensions.
    """
    arguments = re.fullmatch(r'call assert_array_equal\(\[(.*)\], \[(.*)\], "t"(.*)\)', case.statement)
    assert arguments is not None, case.statement
    ones: str = ", ".join(["1"] * rank)
    return Check(
        f"{case.name}_{rank}",
        [f"call assert_array_equal(reshape([{arguments[1]}], [{ones}]), reshape([{arguments[2]}], [{ones}]),"
         f' "t"{arguments[3]})'],
        None, () if case.passes else (case.shows or ("",)),
    )


# The rules for tolerances, NaN, infinity, and complex numbers are those of one dimension.
VALUE_CHECKS: list[Check] = [
    add_dimensions(case, rank) for case in create_real_cases() if case.name.endswith("_array") for rank in [2, 7]
    if "14_empty" not in case.name
]

MATRIX: str = "reshape([1, 2, 3, 4, 5, 6], [2, 3])"
OTHER_CHECKS: list[Check] = [
    # ASSERT-3 The number of elements is the same, but the shape is not.
    Check("shape_exchanged", [f'call assert_array_equal({MATRIX}, reshape([1, 2, 3, 4, 5, 6], [3, 2]), "t")'],
          show_shapes((2, 3), (3, 2))),
    Check("empty_same", ['call assert_array_equal(empty_0_3, empty_0_3, "t")']),
    Check("empty_exchanged", ['call assert_array_equal(empty_0_3, empty_3_0, "t")'], show_shapes((0, 3), (3, 0))),
    Check("empty_other_length", ['call assert_array_equal(empty_0_3, empty_0_3(:, :2), "t")'],
          show_shapes((0, 3), (0, 2))),
    Check("empty_and_not", [f'call assert_array_equal(empty_0_3, {MATRIX}, "t")'], show_shapes((0, 3), (2, 3))),
    # ASSERT-14 Only the tolerance is reported.
    Check("tolerance_and_shape", ['call assert_array_equal(real(numbers), real(numbers(:, :2)), "t", tol=-1.0)'],
          "Invalid tolerance (negative, NaN, or infinite): tol = -1.00000000E+000, rtol = 0.00000000E+000"),
    # ASSERT-9 Strings.
    Check("trailing_blanks", ['call assert_array_equal(reshape(["a", "b"], [1, 2]), reshape(["a ", "b "], [1, 2]), "t")'],
          'Arrays differ at index (1, 1): expected = "a " (length 2) vs actual = "a" (length 1) (2 of 2 elements differ)'),
    Check("string_position", ['call assert_array_equal(reshape(["ab", "cd"], [1, 2]), reshape(["ab", "ce"], [1, 2]), "t")'],
          'Arrays differ at index (1, 2): expected = "ce" (length 2) vs actual = "cd" (length 2) (1 of 2 elements differ)'),
    # ASSERT-4 rtol refers to each expected element.
    Check("rtol_of_each_element",
          ['call assert_array_equal(reshape([110.0, 2.0], [1, 2]), reshape([100.0, 1.0], [1, 2]), "t", rtol=0.5)'],
          f"Arrays differ at index (1, 2): expected = {ONE32} vs actual = {TWO32} (1 of 2 elements differ)"),
    # ASSERT-10 The lower bounds have no effect.
    Check("lower_bounds", ['call assert_array_equal(shifted, numbers, "t")']),
    Check("lower_bounds_different",
          ["shifted(1, 7) = 0", 'call assert_array_equal(shifted, numbers, "t")', "shifted(1, 7) = numbers(4, 3)"],
          "Arrays differ at index (4, 3): expected = 43 vs actual = 0 (1 of 12 elements differ)"),
    # Sections in reverse order, with steps, and with a fixed subscript. An element is 10 * row + column.
    Check("reversed", ['call assert_array_equal(numbers(3:1:-1, :), numbers(1:3, :), "t")'],
          "Arrays differ at index (1, 1): expected = 11 vs actual = 31 (6 of 9 elements differ)"),
    Check("reversed_both", ['call assert_array_equal(numbers(3:1:-1, 3:1:-1), numbers(3:1:-1, 3:1:-1), "t")']),
    Check("with_steps", ['call assert_array_equal(numbers(::2, ::2), reshape([11, 31, 13, 34], [2, 2]), "t")'],
          "Arrays differ at index (2, 2): expected = 34 vs actual = 33 (1 of 4 elements differ)"),
    Check("fixed_subscript", ["cube(2, :, :) = numbers", 'call assert_array_equal(cube(2, :, :), numbers, "t")']),
    Check("vector_subscript", ['call assert_array_equal(numbers([4, 1], :), numbers([4, 2], :), "t")'],
          "Arrays differ at index (2, 1): expected = 21 vs actual = 11 (3 of 6 elements differ)"),
    # Other actual arguments. The allocatable arrays are those of the groups above.
    Check("pointer", ["selected => numbers(2:3, :)", 'call assert_array_equal(selected, numbers(2:3, :), "t")']),
    Check("function_result", ['call assert_array_equal(transpose(create_matrix()), transpose(numbers), "t")']),
    Check("function_result_different", ['call assert_array_equal(create_matrix(), 2 * numbers, "t")'],
          "Arrays differ at index (1, 1): expected = 22 vs actual = 11 (12 of 12 elements differ)"),
    Check("components", ["points%x = real(numbers)", "points%y = 0.0",
                         'call assert_array_equal(points%x, real(numbers), "t")']),
    Check("components_different", ["points%x = real(numbers)", "points(2, 3)%x = 1.0",
                                   'call assert_array_equal(points%x, real(numbers), "t", tol=0.5)'],
          "Arrays differ at index (2, 3): expected = 2.30000000E+001 vs actual = 1.00000000E+000"
          " (1 of 12 elements differ)"),
    Check("keywords", ['call assert_array_equal(actual=numbers, expected=numbers, test_name="t")']),
]

GROUPS: list[tuple[list[str], list[str], list[Check]]] = [
    *(create_group(element, rank) for element in TYPES for rank in RANKS),
    *(([], [], VALUE_CHECKS[start:start + 40]) for start in range(0, len(VALUE_CHECKS), 40)),
    ([], [], OTHER_CHECKS),
]
CHECKS: list[Check] = [check for _, _, checks in GROUPS for check in checks]

# Large arrays, with and without gaps between their elements. Each type is tested with two
# dimensions, and one type with seven.
LARGE_CASES: list[str] = [
    *(f"{element.name}_{kind}" for element in TYPES for kind in ["contiguous", "section"]),
    "rank_7_contiguous", "rank_7_section",
]


def break_line(statement: str) -> str:
    """
    Break a statement at its commas, because its length is limited.
    """
    return statement.replace(", ", ", &\n            ") if len(statement) > 110 else statement


def create_large_procedure(name: str, declaration: str, first: str, second: str, lengths: list[int]) -> str:
    """
    Create a procedure that compares large arrays, which differ only in their last elements.
    """
    colons: str = ", ".join([":"] * len(lengths))
    section: str = ", ".join(["::2"] + [":"] * (len(lengths) - 1))
    last: str = ", ".join(map(str, lengths))
    total: str = ", ".join(map(str, [2 * lengths[0], *lengths[1:]]))
    last_of_total: str = ", ".join(map(str, [2 * lengths[0] - 1, *lengths[1:]]))
    return f"""
    subroutine large_{name}(is_section)
        logical, intent(in) :: is_section
        {declaration}, allocatable :: actual({colons})
        {declaration}, allocatable :: expected({colons})

        if (is_section) then
            allocate (actual({total}), expected({total}))
            actual = {first}
            expected = {first}
            call assert_array_equal(actual({section}), expected({section}), "t")
            expected({last_of_total}) = {second}
            call assert_array_equal(actual({section}), expected({section}), "t")
        else
            allocate (actual({last}), expected({last}))
            actual = {first}
            expected = {first}
            call assert_array_equal(actual, expected, "t")
            expected({last}) = {second}
            call assert_array_equal(actual, expected, "t")
        end if
    end subroutine
"""


# Shapes of the large arrays, with 2.1 and 2.6 million elements.
LARGE_LENGTHS: list[int] = [1500, 1400]
LARGE_LENGTHS_RANK_7: list[int] = [20, 16, 8, 8, 8, 4, 4]


# Values and procedures that all checks use.
SUPPORT_MODULE: str = """module support
    use, intrinsic :: iso_fortran_env
    use, intrinsic :: ieee_arithmetic
    use fortest_assertions
    implicit none

    type :: point_type
        real :: x
        real :: y
    end type

    integer, target :: numbers(4, 3)
    integer, pointer :: selected(:, :)
    integer :: shifted(-2:1, 5:7)
    integer :: cube(2, 4, 3)
    integer :: empty_0_3(0, 3)
    integer :: empty_3_0(3, 0)
    type(point_type) :: points(4, 3)
    ! These are volatile, so that the compiler cannot evaluate them in advance.
    real(real32), volatile :: nan_real32
    real(real64), volatile :: nan_real64
    real(real32), volatile :: infinity_real32
    real(real64), volatile :: infinity_real64
contains

    subroutine prepare()
        integer :: column
        integer :: row

        nan_real32 = ieee_value(1.0_real32, ieee_quiet_nan)
        nan_real64 = ieee_value(1.0_real64, ieee_quiet_nan)
        infinity_real32 = ieee_value(1.0_real32, ieee_positive_inf)
        infinity_real64 = ieee_value(1.0_real64, ieee_positive_inf)
        numbers = reshape([((10 * row + column, row = 1, 4), column = 1, 3)], [4, 3])
        shifted = numbers
    end subroutine

    subroutine run_check(name, check)
        character(len=*), intent(in) :: name
        interface
            subroutine check()
            end subroutine
        end interface

        print "(A)", "BEGIN " // name
        call reset_stats()
        call check()
        call print_summary(stop_on_failure=.false.)
        print "(A)", "END"
    end subroutine

    function create_matrix() result(matrix)
        integer :: matrix(4, 3)

        matrix = numbers
    end function
end module
"""

# Number of compilers that run at the same time.
COMPILER_COUNT: int = min(4, os.cpu_count() or 1)


def create_sources() -> dict[str, str]:
    """
    Create the source files by their names.

    The program executes all checks, or the large case given as its argument. Each group has
    a module of its own, so that the files can be compiled at the same time.
    """
    # Each check is a procedure of its own. Compilers may reserve the stack for all temporary
    # arrays of a procedure when it is called, so a procedure with many checks could exhaust it.
    # run_check is in another file, so that the checks are not merged into their caller.
    modules: list[str] = []
    for number, (declarations, start, checks) in enumerate(GROUPS):
        lines: list[str] = [
            *start, *(f'call run_check("{check.name}", check_{index})' for index, check in enumerate(checks))
        ]
        bodies: list[tuple[str, list[str]]] = [
            (f"group_{number}", lines), *((f"check_{index}", check.statements) for index, check in enumerate(checks)),
        ]
        modules.append(
            f"module part_{number}\n    use support\n    implicit none\n    private\n\n    public :: group_{number}\n\n"
            + "".join(f"    {declaration}\n" for declaration in declarations) + "contains\n"
            + "".join(
                f"\n    subroutine {name}()\n"
                + "".join(f"        {break_line(statement)}\n" for statement in statements) + "    end subroutine\n"
                for name, statements in bodies
            ) + "end module\n"
        )

    # The procedures with large arrays are external.
    procedures: list[str] = []
    for element in TYPES:
        procedures.append(create_large_procedure(
            element.name, element.declaration, element.first, element.second, LARGE_LENGTHS
        ))
    procedures.append(create_large_procedure(
        "rank_7", "real(real64)", "1.0_real64", "2.0_real64", LARGE_LENGTHS_RANK_7
    ))

    calls: str = "".join(f"        call group_{number}()\n" for number in range(len(GROUPS)))
    branches: str = "".join(
        f'    case ("{name}")\n        call large_{name.rpartition("_")[0]}({".true." if "section" in name else ".false."})\n'
        "        call print_summary(stop_on_failure=.false.)\n"
        for name in LARGE_CASES
    )
    sources: dict[str, str] = {"support.f90": SUPPORT_MODULE}
    for number, module in enumerate(modules):
        sources[f"part_{number}.f90"] = module
    for number, procedure in enumerate(procedures):
        sources[f"large_{number}.f90"] = procedure.replace(
            "\n        ", "\n        use support\n        implicit none\n        ", 1
        )
    uses: str = "".join(f"    use part_{number}\n" for number in range(len(GROUPS)))
    sources["main.f90"] = f"""program array_cases
    use support
{uses}    implicit none

    character(len=100) :: case_name

    call prepare()
    call get_command_argument(1, case_name)
    select case (case_name)
    case ("")
{calls}{branches}    case default
        error stop 99
    end select
end program
"""
    return sources


def run_command(command: list[str | Path], directory: Path, has_small_stack: bool = False) -> tuple[int, str]:
    """
    Run a command, and return its exit code and its output without colors.

    Parameters
    ----------
    command : list[str | Path]
        Command and its arguments
    directory : Path
        Working directory
    has_small_stack : bool
        Whether to limit the stack to STACK_BYTES. On Windows, the limit is part of the
        executable, and is smaller
    """
    def limit_stack() -> None:
        """
        Set the limit in the child process.
        """
        import resource
        resource.setrlimit(resource.RLIMIT_STACK, (STACK_BYTES, resource.getrlimit(resource.RLIMIT_STACK)[1]))

    completed = subprocess.run(
        list(map(str, command)), cwd=directory, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=COMMAND_TIMEOUT_SECONDS,
        **({"preexec_fn": limit_stack} if has_small_stack and sys.platform != "win32" else {}),
    )
    text: str = completed.stdout.decode("utf-8", "backslashreplace").replace("\r\n", "\n")
    return completed.returncode, re.sub(r"\x1b\[[0-9;]*m", "", text)


@pytest.fixture(scope="module", params=OPTIMIZATION_FLAGS[COMPILER], ids=" ".join)
def executable(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """
    Build the program with one set of optimization flags.
    """
    directory: Path = tmp_path_factory.mktemp("arrays")
    sources: dict[str, str] = create_sources()
    for name, text in sources.items():
        (directory / name).write_text(text, encoding="utf-8")

    def compile_files(files: list[str | Path]) -> None:
        """
        Compile files, and stop at an error.
        """
        exit_code, output = run_command([COMPILER, *request.param, "-c", *files], directory)
        if exit_code != 0:
            raise RuntimeError(f"The program was not compiled:\n{output[:5000]}")

    # Each step needs the modules of the preceding one. The files of the second step are
    # independent of each other.
    compile_files([*LIBRARY_SOURCES, "support.f90"])
    names: list[str] = [name for name in sources if name not in ["support.f90", "main.f90"]]
    with ThreadPoolExecutor(COMPILER_COUNT) as executor:
        list(executor.map(compile_files, [names[start::16] for start in range(16)]))
    compile_files(["main.f90"])

    # Link all of them.
    path: Path = directory / "cases.exe"
    objects: list[str] = [f"{Path(source).stem}.o" for source in [*LIBRARY_SOURCES, *sources]]
    exit_code, output = run_command([COMPILER, *objects, "-o", path], directory)
    if exit_code != 0:
        raise RuntimeError(f"The program was not linked:\n{output[:5000]}")
    return path


@pytest.fixture(scope="module")
def outputs(executable: Path) -> dict[str, str]:
    """
    Run all checks, and return the output of each one by its name.
    """
    exit_code, output = run_command([executable], executable.parent, has_small_stack=True)
    assert exit_code == 0, output[-2000:]
    return dict(re.findall(r"^BEGIN (\S+)\n(.*?)^END$", output, re.M | re.S))


def create_output(is_passed: bool, reasons: str = "") -> str:
    """
    Create the output of one assertion with the counts after it.
    """
    line: str = "=" * 50
    return (
        f"[{'PASS' if is_passed else 'FAIL'}] t\n{reasons}\n{line}\nTotal tests: 1\n"
        f"[PASS] {int(is_passed):4}\n[FAIL] {int(not is_passed):4}\n{line}\n"
    )


def test_all_checks_are_executed(outputs: dict[str, str]) -> None:
    """
    ASSERT-2 Every type and number of dimensions has its checks, and none is missing.
    """
    assert list(outputs) == [check.name for check in CHECKS]
    assert len(set(outputs)) == len(CHECKS)
    assert {f"{element.name}_{rank}_equal" for element in TYPES for rank in range(1, 8)} <= set(outputs)


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.name)
def test_check(outputs: dict[str, str], check: Check) -> None:
    """
    ASSERT-2 to ASSERT-10, ASSERT-14, ASSERT-16 One assertion is counted, with the required message.
    """
    output: str = outputs[check.name]
    if check.texts:
        reason = re.search(r"^ {7}(.*)$", output, re.M)
        assert reason is not None, output
        assert output == create_output(False, f"{reason[0]}\n")
        for text in check.texts:
            assert text in reason[1]
    elif check.message is not None:
        assert output == create_output(False, f"       {check.message}\n")
    else:
        assert output == create_output(True)


@pytest.mark.parametrize("name", LARGE_CASES)
def test_large_arrays(executable: Path, name: str) -> None:
    """
    ASSERT-16, ASSERT-17 Large arrays need no large stack, and count as one assertion.
    """
    exit_code, output = run_command([executable, name], executable.parent, has_small_stack=True)
    lengths: list[int] = LARGE_LENGTHS_RANK_7 if name.startswith("rank_7") else LARGE_LENGTHS
    assert exit_code == 0, output
    assert output.startswith("[PASS] t\n[FAIL] t\n")
    assert f" at index {show(tuple(lengths))}: " in output
    assert f" (1 of {math.prod(lengths)} elements differ)" in output
    assert "Total tests: 2\n" in output


@pytest.mark.parametrize(("actual", "expected"), [
    ("[1, 2]", "reshape([1, 2], [1, 2])"),
    ("reshape([1, 2], [1, 2])", "reshape([1, 2], [1, 1, 2])"),
    ("reshape([1, 2], [1, 2])", "1"),
    ("reshape([1, 2], [1, 2])", "reshape([1.0, 2.0], [1, 2])"),
], ids=["1_and_2", "2_and_3", "2_and_scalar", "types"])
def test_different_ranks_are_not_compiled(tmp_path: Path, actual: str, expected: str) -> None:
    """
    ASSERT-2 Arrays with another number of dimensions, or another type, are a compile-time error.
    """
    exit_code, output = run_command([COMPILER, "-c", *LIBRARY_SOURCES], tmp_path)
    assert exit_code == 0, output

    # The same program is compiled with equal ranks, so that no other error is mistaken for this one.
    for other, is_valid in [(actual, True), (expected, False)]:
        (tmp_path / "main.f90").write_text(
            f'program main\nuse fortest_assertions\ncall assert_array_equal({actual}, {other}, "t")\nend program\n'
        )
        exit_code, output = run_command([COMPILER, "-c", "main.f90"], tmp_path)
        assert (exit_code == 0) == is_valid, output


def test_generated_module(tmp_path: Path) -> None:
    """
    The module in the repository is the output of the script.
    """
    # The script writes next to itself, so run a copy.
    name: str = "module_fortest_array_assertions.f90"
    (tmp_path / "tools").mkdir()
    (tmp_path / "src").mkdir()
    script: str = shutil.copy(LIBRARY_DIRECTORY / "tools" / "generate_array_assertions.py", tmp_path / "tools")
    subprocess.run([sys.executable, "-I", script], check=True, timeout=COMMAND_TIMEOUT_SECONDS)

    # Git may convert the line endings.
    present: bytes = (LIBRARY_DIRECTORY / "src" / name).read_bytes().replace(b"\r\n", b"\n")
    assert present == (tmp_path / "src" / name).read_bytes()
