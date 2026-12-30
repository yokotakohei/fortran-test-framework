"""
Tests of the discovery of tests and of the directives (DISCOVER, DIRECTIVE).
"""

# A test that disappears without a message is the worst failure of the discovery.
# Therefore, most cases state either the tests that must be found, or the line and
# the text of the message that must be shown.

import os
import re
from pathlib import Path

import pytest

from fortest.discovery import Discovery, discover_tests


def discover(directory: Path, **files: str | bytes) -> Discovery:
    """
    Write test files, and discover the tests in them.

    Parameters
    ----------
    directory : Path
        Empty directory for the files
    **files : str | bytes
        Content of each file, by its name without ".f90"

    Returns
    -------
    Discovery
        Tests, warnings, and errors
    """
    for name, content in files.items():
        data: bytes = content if isinstance(content, bytes) else content.encode()
        (directory / f"{name}.f90").write_bytes(data)
    return discover_tests(directory)


def names(discovery: Discovery) -> list[str]:
    """
    Get the names of the tests, and check that there are no errors.
    """
    assert [str(error) for error in discovery.errors] == []
    return [test.name for test in discovery.tests]


def in_module(body: str, specification: str = "") -> str:
    """
    Create a module whose procedures start in line 4.
    """
    return f"module test_m\n{specification}\ncontains\n{body}\nend module\n"


def check_problem(problems: list, line: int | None, text: str, file_name: str = "test_a.f90") -> None:
    """
    Check that there is exactly one problem, and that it shows its place and its text.
    """
    assert len(problems) == 1, [str(problem) for problem in problems]
    place: str = file_name if line is None else f"{file_name}:{line}"
    assert re.search(rf"{re.escape(place)}: .*{re.escape(text)}", str(problems[0])), str(problems[0])


# Files and their order.


def test_target_files(tmp_path: Path) -> None:
    """
    DISCOVER-1, DISCOVER-8 Only the target files are read, in the order of their names.
    """
    # Every module is named after its file. The files are not written in order.
    files = ["test_b", "module_test_a", "test_a", "test_C", "helper", "my_test_c", "module_testing"]
    for name in files:
        (tmp_path / f"{name}.f90").write_text(
            f"module m_{name}\ncontains\nsubroutine test_x()\nend subroutine\nend module\n"
        )
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "test_c.f90").write_text("not Fortran")
    (tmp_path / "test_directory.f90").mkdir()

    # Uppercase letters precede lowercase letters. This differs from many locales.
    assert names(discover_tests(tmp_path)) == [
        f"m_{name}.test_x" for name in ["module_test_a", "test_C", "test_a", "test_b"]
    ]


@pytest.mark.parametrize("parent", ["", "part"])
def test_build_directories(tmp_path: Path, parent: str) -> None:
    """
    DISCOVER-16 Directories of the build systems are not examined, at any depth.
    """
    write = in_module("subroutine test_x\nend")
    (tmp_path / "test_a.f90").write_text(write)
    project: Path = tmp_path / parent
    for directory in ["build/dependencies/library/test", "other/test", "source/build"]:
        (project / directory).mkdir(parents=True)
        (project / directory / "test_b.f90").write_text(write)

    # Without the files of the build systems, the names of the directories mean nothing.
    assert len(discover_tests(tmp_path).warnings) == 3

    # CMake marks its directory, and fpm uses the directory next to its manifest.
    (project / "other" / "CMakeCache.txt").write_text("")
    (project / "fpm.toml").write_text("")
    discovery = discover_tests(tmp_path)
    assert names(discovery) == ["test_m.test_x"]
    check_problem(discovery.warnings, None, "subdirectory", str(Path("source", "build", "test_b.f90")))


@pytest.mark.parametrize("name", [
    "test_a.F90", "Test_a.f90", "TEST_A.f90", "Module_Test_a.f90",
    "test_a.f95", "test_a.f03", "test_a.f08", "test_a.f18", "test_a.f", "test_a.for", "test_a.FTN",
])
def test_similar_file_name(tmp_path: Path, name: str) -> None:
    """
    DISCOVER-11 A file that looks like a target file is not ignored silently.
    """
    (tmp_path / "test_z.f90").write_text(in_module("subroutine test_x\nend"))
    (tmp_path / name).write_text("not examined")

    discovery = discover_tests(tmp_path)
    assert names(discovery) == ["test_m.test_x"]
    check_problem(discovery.warnings, None, "not examined", name)


def test_file_without_tests(tmp_path: Path) -> None:
    """
    DISCOVER-11 A target file without tests causes a warning.
    """
    discovery = discover(
        tmp_path, test_a="module helper\nend module\n", test_b=in_module("subroutine test_x\nend")
    )
    assert names(discovery) == ["test_m.test_x"]
    check_problem(discovery.warnings, None, "no test")


@pytest.mark.parametrize("content", [None, "", "module m\nend module\n"])
def test_no_tests(tmp_path: Path, content: str | None) -> None:
    """
    DISCOVER-9 Finding no test is an error.
    """
    files = {} if content is None else {"test_a": content}
    discovery = discover(tmp_path, **files)
    assert len(discovery.errors) == 1
    assert "no tests" in str(discovery.errors[0])


def test_unreadable_file(tmp_path: Path) -> None:
    """
    DISCOVER-12 A target file that cannot be opened is an error.
    """
    try:
        (tmp_path / "test_a.f90").symlink_to(tmp_path / "missing")
    except OSError:
        pytest.skip("symbolic links are not available")
    assert any("test_a.f90" in str(error) for error in discover_tests(tmp_path).errors)


# Forms of procedures and modules.


@pytest.mark.parametrize("body", [
    "subroutine test_a()\nend subroutine test_a",
    "subroutine test_a\nend subroutine",
    "subroutine test_a ( )\nendsubroutine",
    "subroutine test_a()\nendsubroutine test_a",
    "subroutine test_a\nend",
    "SubRoutine test_a()\nEND SUBROUTINE",
    "\tsubroutine\ttest_a\t()\n\tend\tsubroutine",
    "pure subroutine test_a()\nend",
    "recursive subroutine test_a()\nend",
    "impure recursive subroutine test_a()\nend",
    "non_recursive subroutine test_a()\nend",
    "module subroutine test_a()\nend",
    "pure module subroutine test_a\nend",
    "subroutine test_a() bind(c)\nend",
    'subroutine test_a() bind(c, name="test_b(x)")\nend',
    "elemental subroutine test_a()\nend",
    # Several statements in one line.
    "subroutine test_a(); end subroutine",
    "subroutine test_a();;x = 1;end;",
    "; subroutine test_a; end",
    # Continuation lines, also with comments, blank lines, and divided names.
    "subroutine &\n  test_a &\n  ()\nend",
    "subroutine & ! subroutine test_b\n\n  ! subroutine test_c &\n  & test_a()\nend",
    "subrou&\n&tine test&\n   &_a()\nend sub&\n&routine",
    "pure &\n&subroutine test_a(&\n&)\nend",
    "subroutine test_a() ! end subroutine\nend",
    # Comments and strings that look like code.
    "! subroutine test_b()\nsubroutine test_a()\nend",
    "subroutine test_a()\nprint *, 'subroutine test_b()'\nend",
    'subroutine test_a()\nprint *, "a ! b"; x = "&"; end',
    'subroutine test_a()\nprint *, "a""! b", \'it\'\'s ! c\'; end',
    'subroutine test_a()\nx = "a &\n  & subroutine test_b()"\nend',
    'subroutine test_a()\nx = "a &\n\n! comment "\n  & end &\n  &"\nend',
    'subroutine test_a()\nx = "a"&\n&"! b"\nend',
    "subroutine test_a()\nx = 'a \"'; y = \" ' \" ! \"\nend",
    # Names that are also keywords.
    "subroutine test_a()\nend = 1\nmodule = 2\ninterface = 3\ntype = 4\nprogram = 5\n"
    "contains = 6\nsubroutine = 7\nfunction(1) = 8\nendsubroutine = 9\ninterface(2) = 1\nend",
    "subroutine test_a()\n10 continue\n20 end",
])
def test_procedure_form(tmp_path: Path, body: str) -> None:
    """
    DISCOVER-2, DISCOVER-4, DISCOVER-7 Every form of a procedure is found, and nothing else.
    """
    # The tests before and after it show that the nesting is counted correctly.
    before = "subroutine test_first\nend"
    after = "subroutine test_last\nend"
    discovery = discover(tmp_path, test_a=in_module(f"{before}\n{body}\n{after}"))

    assert names(discovery) == ["test_m.test_first", "test_m.test_a", "test_m.test_last"]
    assert discovery.warnings == []


@pytest.mark.parametrize("body", [
    # Internal procedures.
    "subroutine helper()\ncontains\nsubroutine test_b\nend\nfunction test_c()\nend\nend subroutine",
    "integer function helper(x) result(y)\ncontains\nsubroutine test_b\nend\nend function helper",
    # Functions with all forms of types.
    *[f"{prefix} function helper(x)\nend" for prefix in [
        "", "integer", "real(8)", "real(kind=8)", "real*8", "double precision", "character(len=*)",
        "character(len=len('(a)'))", "type(t)", "class(t)", "pure integer", "logical elemental",
        "complex(kind(1.0d0)) recursive",
    ]],
    "real(8)function helper(x)\nend",
    # Constructs with an end of their own.
    "subroutine helper()\nblock\ninteger :: i\nend block\nassociate (a => b)\nend associate\n"
    "do i = 1, 2\nif (a) then\nend if\nend do\nselect type (x)\ntype is (integer)\nclass default\n"
    "end select\nwhere (m)\nendwhere\ncritical\nend critical\nend",
    "subroutine helper()\ninterface\nsubroutine test_b()\nend subroutine\nend interface\nend",
    "subroutine helper()\ntype :: t\nend type\ntype(t) :: x\nend",
])
def test_other_procedures(tmp_path: Path, body: str) -> None:
    """
    DISCOVER-4 Other procedures and their contents are neither tests nor problems.
    """
    after = "subroutine test_last\nend"
    discovery = discover(tmp_path, test_a=in_module(f"{body}\n{after}"))
    assert names(discovery) == ["test_m.test_last"]
    assert discovery.warnings == []


@pytest.mark.parametrize("specification", [
    "interface\nsubroutine test_b()\nend subroutine\nsubroutine test_c()\nend\nend interface",
    "abstract interface\nsubroutine test_b()\nend subroutine test_b\nend interface",
    "interface test_b\nmodule procedure test_c, test_d\nend interface test_b",
    "interface operator(+)\nmodule procedure add\nend interface operator(+)",
    "interface assignment (=)\nprocedure set\nendinterface",
    "interface\nmodule subroutine test_b(x)\nend subroutine\nmodule function test_c()\nend function\nend interface",
    "type :: t\ninteger :: i\nprivate\ncontains\nprivate\nprocedure :: test_b\nend type",
    "type t\nend type t\ntype, extends(t) :: u\nend type\ntype, abstract :: v; end type v\ntype(t) :: x",
    "type :: t(k)\ninteger, kind :: k\nend type",
    "enum, bind(c)\nenumerator :: test_b\nend enum",
    "implicit none; integer, private :: test_b; integer, public :: test_c",
])
def test_specification_part(tmp_path: Path, specification: str) -> None:
    """
    DISCOVER-4 Interfaces and types, also those with contains, hold no tests.
    """
    discovery = discover(tmp_path, test_a=in_module("subroutine test_last\nend", specification))
    assert names(discovery) == ["test_m.test_last"]
    assert discovery.warnings == []


def test_modules(tmp_path: Path) -> None:
    """
    DISCOVER-3, DISCOVER-8 Several modules in a file are read, with their own names.
    """
    discovery = discover(tmp_path, test_a=(
        "MODULE Second_Name\ncontains\nsubroutine Test_Z\nend\nsubroutine test_a\nend\n"
        "endmodule second_name\nmodule &\nfirst\ncontains\nsubroutine test_a\nend\nend\n"
        "module no_procedures\nend module\nblock data\nend block data\nblock data x\nend\n"
    ))
    assert names(discovery) == ["Second_Name.Test_Z", "Second_Name.test_a", "first.test_a"]
    assert [test.line for test in discovery.tests] == [3, 5, 11]


@pytest.mark.parametrize("convert", [
    lambda text: text.replace(b"\n", b"\r\n"),
    lambda text: b"\xef\xbb\xbf" + text,
    lambda text: text.rstrip(b"\n"),
    lambda text: text.replace(b"\n", b"\r\n").rstrip(b"\r\n"),
    # Shift_JIS, whose second byte can be a backslash.
    lambda text: text.replace("テスト".encode(), "表示".encode("shift_jis")),
    # These characters end a line for some functions of Python, but not in Fortran.
    lambda text: text.replace("テスト".encode(), "a\u2028b\x0cc\x85".encode()),
], ids=["crlf", "bom", "no_final_line_break", "crlf_no_final", "shift_jis", "separators"])
def test_encoding(tmp_path: Path, convert) -> None:
    """
    DISCOVER-2 Line endings, a byte order mark, and other encodings do not matter.
    """
    text = "module test_m ! テスト\ncontains\n!> テスト\nsubroutine test_a &\n()\nend\nend module\n"
    discovery = discover(tmp_path, test_a=convert(text.encode()))
    assert names(discovery) == ["test_m.test_a"]
    assert discovery.tests[0].line == 4


# Procedures that are not run.


@pytest.mark.parametrize(("body", "line", "text"), [
    ("subroutine test_a(x)\nend", 4, "arguments"),
    ("subroutine test_a(*)\nend", 4, "arguments"),
    ("\nsubroutine &\ntest_a(x, &\ny)\nend", 5, "arguments"),
    ("function test_a()\nend", 4, "function"),
    ("logical function test_a() result(x)\nend", 4, "function"),
    ("module procedure test_a\nend procedure", 4, "module procedure"),
    ("subroutine helper\nentry test_a\nend", 5, "entry"),
])
def test_procedure_that_is_not_run(tmp_path: Path, body: str, line: int, text: str) -> None:
    """
    DISCOVER-5 A test_* procedure that cannot be called causes a warning.
    """
    discovery = discover(tmp_path, test_a=in_module(f"{body}\nsubroutine test_last\nend"))
    assert names(discovery) == ["test_m.test_last"]
    check_problem(discovery.warnings, line, text)
    assert "test_a" in str(discovery.warnings[0]).split(": ", 1)[1]


@pytest.mark.parametrize("unit", [
    "submodule (test_m) s\ncontains\n{}\nend submodule s",
    "submodule (test_m:s) s2\ncontains\n{}\nend",
    "{}",
])
def test_procedure_outside_a_module(tmp_path: Path, unit: str) -> None:
    """
    DISCOVER-5 Tests in a submodule or outside a module cause a warning.
    """
    text = unit.format("subroutine test_a()\nend subroutine")
    discovery = discover(tmp_path, test_a=f"{text}\n{in_module('subroutine test_last')}".replace(
        "subroutine test_last\n", "subroutine test_last\nend\n"
    ))
    assert names(discovery) == ["test_m.test_last"]
    assert len(discovery.warnings) == 1
    assert "module" in str(discovery.warnings[0])


def test_include_line(tmp_path: Path) -> None:
    """
    DISCOVER-13 An included file is not examined, which causes a warning.
    """
    body = "subroutine test_a\ninclude 'statements.inc'\nend\nINCLUDE \"tests.inc\""
    discovery = discover(tmp_path, test_a=in_module(body))
    assert names(discovery) == ["test_m.test_a"]
    check_problem(discovery.warnings, 7, "include")


@pytest.mark.parametrize("name", ["test_a.f90", "module_test_a.f90"])
@pytest.mark.parametrize("directory", ["unit", "unit/deep/er", "build", "test_x.f90"])
def test_file_in_a_subdirectory(tmp_path: Path, directory: str, name: str) -> None:
    """
    DISCOVER-16 A test file in a subdirectory causes a warning, and is not run.
    """
    (tmp_path / "test_z.f90").write_text(in_module("subroutine test_x\nend"))
    (tmp_path / directory).mkdir(parents=True)
    (tmp_path / directory / name).write_text("not Fortran")
    (tmp_path / directory / "helper.f90").write_text("not Fortran")

    discovery = discover_tests(tmp_path)
    assert names(discovery) == ["test_m.test_x"]
    check_problem(discovery.warnings, None, "subdirectory", name)
    assert Path(directory).name in str(discovery.warnings[0])


def test_only_files_in_subdirectories(tmp_path: Path) -> None:
    """
    DISCOVER-9, DISCOVER-16 The error of a directory without tests is not the only message.
    """
    (tmp_path / "unit").mkdir()
    (tmp_path / "unit" / "test_a.f90").write_text(in_module("subroutine test_x\nend"))
    discovery = discover_tests(tmp_path)
    check_problem(discovery.warnings, None, "subdirectory")
    assert len(discovery.errors) == 1


def test_directories_that_are_not_examined(tmp_path: Path) -> None:
    """
    DISCOVER-16 Hidden directories, the build directory, and symbolic links are ignored.
    """
    for directory in [".hidden/a", "unit/.hidden", "unit/build", "outside"]:
        (tmp_path / "test" / directory).mkdir(parents=True)
        (tmp_path / "test" / directory / "test_a.f90").write_text("not Fortran")
    (tmp_path / "test" / "outside").rename(tmp_path / "outside")
    (tmp_path / "test" / "test_z.f90").write_text(in_module("subroutine test_x\nend"))
    try:
        (tmp_path / "test" / "link").symlink_to(tmp_path / "outside", target_is_directory=True)
        (tmp_path / "test" / "loop").symlink_to(tmp_path / "test", target_is_directory=True)
    except OSError:
        print("symbolic links are not available")

    # Only a directory with the same path is the build directory, not one with the same name.
    build: Path = tmp_path / "test" / "unit" / "build"
    assert discover_tests(tmp_path / "test", build).warnings == []
    check_problem(discover_tests(tmp_path / "test", tmp_path / "build").warnings, None, "subdirectory")


@pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() == 0, reason="the permissions have no effect"
)
def test_unreadable_subdirectory(tmp_path: Path) -> None:
    """
    DISCOVER-16 A subdirectory that cannot be read causes a warning.
    """
    (tmp_path / "test_z.f90").write_text(in_module("subroutine test_x\nend"))
    (tmp_path / "unit").mkdir(mode=0)
    try:
        check_problem(discover_tests(tmp_path).warnings, None, "cannot be read", "unit")
    finally:
        (tmp_path / "unit").chmod(0o700)


@pytest.mark.parametrize(("body", "warning_count"), [
    ("", 1),
    ("module subroutine test_other()\nend", 1),
    ("subroutine helper\ncontains\nsubroutine test_b()\nend\nend", 1),
    ("MODULE SUBROUTINE Test_B()\nend", 0),
])
def test_declared_module_procedure(tmp_path: Path, body: str, warning_count: int) -> None:
    """
    DISCOVER-5 A test whose body stands in a submodule of another file causes a warning.
    """
    specification = "interface\nmodule subroutine test_b()\nend subroutine\nend interface"
    discovery = discover(tmp_path, test_a=in_module(f"{body}\nsubroutine test_last\nend", specification))
    assert "test_m.test_last" in names(discovery)
    assert len(discovery.warnings) == warning_count
    if warning_count:
        check_problem(discovery.warnings, 3, "test_b is not run, because its body is not in this module")


def test_declared_module_procedure_with_short_body(tmp_path: Path) -> None:
    """
    DISCOVER-5 A body in the same module causes only its own warning.
    """
    specification = "interface\nmodule subroutine test_b\nend subroutine\nend interface"
    body = "module procedure test_b\nend procedure\nsubroutine test_last\nend"
    discovery = discover(tmp_path, test_a=in_module(body, specification))
    assert names(discovery) == ["test_m.test_last"]
    check_problem(discovery.warnings, 7, "module procedure body")


def test_declared_module_procedure_of_a_submodule(tmp_path: Path) -> None:
    """
    DISCOVER-5 A submodule can also declare a procedure whose body stands elsewhere.
    """
    discovery = discover(tmp_path, test_a=in_module("subroutine test_last\nend"), test_b=(
        "submodule (test_m) s\ninterface\nmodule subroutine test_b()\nend\nend interface\nend submodule\n"
    ))
    assert names(discovery) == ["test_m.test_last"]
    assert "test_b.f90:3: test_b is not run" in "".join(map(str, discovery.warnings))


@pytest.mark.parametrize("name", ["fortest_tests", "FORTEST_add_1", "fortest_main", "fortest_x"])
def test_reserved_module_name(tmp_path: Path, name: str) -> None:
    """
    DISCOVER-17 A test module with a name of the generated program is an error with advice.
    """
    text = f"module {name}\ncontains\nsubroutine test_a\nend\nend module\n"
    discovery = discover(tmp_path, test_a=f"\n{text}")
    check_problem(discovery.errors, 2, "Rename")
    assert name in str(discovery.errors[0])


def test_similar_module_names(tmp_path: Path) -> None:
    """
    DISCOVER-17 Other names, and modules without tests, are accepted.
    """
    discovery = discover(tmp_path, test_a=(
        "module fortest_helpers\nend module\nmodule fortests\ncontains\nsubroutine test_a\nend\nend\n"
        "module my_fortest_x\ncontains\nsubroutine test_a\nend\nend\n"
    ))
    assert names(discovery) == ["fortests.test_a", "my_fortest_x.test_a"]


@pytest.mark.parametrize("line", ["!$ subroutine test_b()", "  !$ PURE Subroutine Test_b", "!$\tfunction test_b()"])
def test_line_for_openmp(tmp_path: Path, line: str) -> None:
    """
    DISCOVER-15 A test that exists only with OpenMP causes a warning.
    """
    body = f"subroutine test_a\n!$ x = 1\n!$omp parallel\nend\n{line}\n!$ end"
    discovery = discover(tmp_path, test_a=in_module(body))
    assert names(discovery) == ["test_m.test_a"]
    check_problem(discovery.warnings, 8, "OpenMP")


@pytest.mark.parametrize("lines", [
    "!$ subroutine &\n!$ test_b()",
    "!$ subroutine &\n!$ &test_b()",
    "!$ subroutine & ! comment\n\n! comment\n!$ & test_b()",
    "!$ subrou&\n!$ &tine test&\n!$&_b()",
    "!$ x = 1; subroutine test_b",
    # Only some of the lines are for OpenMP.
    "!$ subroutine &\ntest_b()",
    "!$ module procedure &\n!$ test_b",
])
def test_continued_lines_for_openmp(tmp_path: Path, lines: str) -> None:
    """
    DISCOVER-15 A statement for OpenMP is also found if it is divided.
    """
    discovery = discover(tmp_path, test_a=in_module(f"subroutine test_a\nend\n{lines}\n!$ end subroutine test_b"))
    assert names(discovery) == ["test_m.test_a"]
    check_problem(discovery.warnings, 6, "OpenMP")


def test_unreadable_lines_for_openmp(tmp_path: Path) -> None:
    """
    DISCOVER-15 Lines for OpenMP that cannot be read cause a warning.
    """
    discovery = discover(tmp_path, test_a=in_module("subroutine test_a\n!$ print *, 'a\nend"))
    assert names(discovery) == ["test_m.test_a"]
    check_problem(discovery.warnings, 5, "OpenMP")


@pytest.mark.parametrize("line", [
    "!$ x = omp_get_thread_num()", "!$ call subroutine_of(test_a)", "x = 1 !$ subroutine test_b",
    "!$omp parallel do", "!$ print *, 'subroutine test_b'", "!$ call x(1, &\n!$ 2)",
])
def test_harmless_lines_for_openmp(tmp_path: Path, line: str) -> None:
    """
    DISCOVER-15 Lines for OpenMP that define no test cause no warning.
    """
    discovery = discover(tmp_path, test_a=in_module(f"subroutine test_a\n{line}\nend"))
    assert names(discovery) == ["test_m.test_a"]
    assert discovery.warnings == []


# Files that are rejected.


@pytest.mark.parametrize(("text", "line"), [
    ("program main\nend program", 1),
    ("! comment\n\nPROGRAM &\nmain\nend", 3),
    ("module m\nend module\nprogram main\ncontains\nsubroutine test_a\nend\nend", 3),
    # The statement is optional.
    ("print *, 1\nend", 1),
    ("module m\nend module\nuse m\nimplicit none\ncall x()\nend", 3),
])
def test_main_program(tmp_path: Path, text: str, line: int) -> None:
    """
    DISCOVER-6 A main program is an error with advice.
    """
    discovery = discover(tmp_path, test_a=text, test_b=in_module("subroutine test_x\nend"))
    check_problem(discovery.errors, line, "main program")
    assert "rename" in str(discovery.errors[0])


def test_word_program(tmp_path: Path) -> None:
    """
    DISCOVER-6 The word program in comments and strings has no meaning.
    """
    body = "! program a\nsubroutine test_a\nprint *, 'program b', &\n\"&\n&program c\"\nend"
    assert names(discover(tmp_path, test_a=in_module(body))) == ["test_m.test_a"]


@pytest.mark.parametrize(("text", "line"), [
    # Lines of the preprocessor.
    (in_module("#ifdef X\nsubroutine test_a\nend\n#endif"), 4),
    ("#include \"tests.inc\"\n" + in_module("subroutine test_a\nend"), 1),
    (in_module("subroutine test_a &\n#ifdef X\n()\nend"), 5),
    # Unfinished text.
    ("module m\ncontains\nsubroutine test_a\nend\n", 1),
    ("module m\ncontains\nsubroutine test_a\n", 3),
    (in_module("subroutine test_a\nprint *, 'abc\nend"), 5),
    ("module m\nend module &\n", 2),
    # A wrong nesting.
    (in_module("subroutine test_a\nend function"), 5),
    (in_module("subroutine test_a\nsubroutine test_b\nend\nend"), 5),
    ("module m\ninterface\nend module\n", 3),
    (in_module("subroutine test_a\nend\nend module\nend"), 7),
    # Statements that may define a test, but are not understood.
    (in_module("attributes(host) subroutine test_a()\nend"), 4),
    (in_module("subroutine test_a() result(x)\nend"), 4),
    (in_module("subroutine test_a(\nend"), 4),
    (in_module("subroutine test_ä()\nend"), 4),
    (in_module("subroutine test_a & b\nend"), 4),
])
def test_unreadable_text(tmp_path: Path, text: str, line: int) -> None:
    """
    DISCOVER-12 Text that cannot be read reliably is an error with its line.
    """
    discovery = discover(tmp_path, test_a=text, test_b="module n\ncontains\nsubroutine test_x\nend\nend")
    check_problem(discovery.errors, line, "")


def test_all_errors_are_found(tmp_path: Path) -> None:
    """
    GENERATE-9 The errors of all files are collected.
    """
    discovery = discover(
        tmp_path,
        test_a="program a\nend",
        test_b=in_module("!@skip\nsubroutine test_x\nend\n!@unknown\nsubroutine test_y\nend"),
    )
    assert [re.sub(r".*(test_\w\.f90:\d+): .*", r"\1", str(error)) for error in discovery.errors] == [
        "test_a.f90:1", "test_b.f90:4", "test_b.f90:7"
    ]


@pytest.mark.parametrize("other", ["test_m", "TEST_M"])
def test_modules_with_the_same_name(tmp_path: Path, other: str) -> None:
    """
    DISCOVER-14 Two modules with the same name are an error, in one file and in two.
    """
    # The second module needs no tests, because the compiler could use it instead of the first one.
    first = in_module("subroutine test_a\nend")
    second = f"module n\nend module\nmodule {other}\nend module\n"
    discovery = discover(tmp_path, test_a=first, test_b=second)
    check_problem(discovery.errors, 3, "test_a.f90:1", "test_b.f90")
    (tmp_path / "test_b.f90").unlink()
    check_problem(discover(tmp_path, test_a=first + second).errors, 9, "test_a.f90:1")


# Accessibility.


@pytest.mark.parametrize(("specification", "is_accessible"), [
    ("", True),
    ("public", True),
    ("private", False),
    ("PRIVATE ! comment", False),
    ("private :: test_a", False),
    ("private test_a", False),
    ("private :: other, &\n & TEST_A", False),
    ("private :: other", True),
    ("private :: operator(+), assignment(=), test_a", False),
    ("private; public :: test_a", True),
    ("public :: test_a; private", True),
    ("private; public other, test_a", True),
    ("private; public :: other", False),
    ("public; private :: test_a", False),
    ("public; private :: other", True),
    ("public :: test_a", True),
    # These statements belong to types and variables.
    ("type :: t\nprivate\ninteger :: i\nend type", True),
    ("integer, private :: i", True),
    ("private\ntype :: t\ncontains\nprocedure, public :: test_a\nend type", False),
    ("implicit none (type, external); private", False),
])
def test_accessibility(tmp_path: Path, specification: str, is_accessible: bool) -> None:
    """
    DISCOVER-10 A test that the main program cannot call is an error.
    """
    line_count = specification.count("\n") + 1
    discovery = discover(tmp_path, test_a=in_module("subroutine test_a\nend", specification))
    if is_accessible:
        assert names(discovery) == ["test_m.test_a"]
    else:
        check_problem(discovery.errors, 3 + line_count, "private")
        assert "test_a" in str(discovery.errors[0]).split(": ", 1)[1]


def test_accessibility_belongs_to_one_module(tmp_path: Path) -> None:
    """
    DISCOVER-10 The statements of one module do not affect another one.
    """
    text = in_module("subroutine test_a\nend", "private; public :: test_a")
    other = text.replace("test_m", "n").replace("private; public :: test_a", "")
    assert names(discover(tmp_path, test_a=text + other)) == ["test_m.test_a", "n.test_a"]

    # A private procedure that is not a test is allowed.
    text = in_module("subroutine helper\nend\nsubroutine test_a\nend", "private helper")
    assert names(discover(tmp_path, test_a=text)) == ["test_m.test_a"]


# Directives.


def discover_directives(directory: Path, comments: str, procedure: str = "test_a"):
    """
    Discover one test with the given comments before it, which start in line 4.
    """
    discovery = discover(directory, test_a=in_module(f"{comments}\nsubroutine {procedure}()\nend"))
    assert names(discovery) == [f"test_m.{procedure}"]
    return discovery.tests[0]


@pytest.mark.parametrize(("directive", "values"), [
    # DIRECTIVE-1, DIRECTIVE-2 Reasons.
    ("!@x_fail reason", {"x_fail": "reason"}),
    ("  !@skip   two  words  ", {"skip": "two  words"}),
    ("!@skip\treason ! & \" ' ; !@x_fail", {"skip": "reason ! & \" ' ; !@x_fail"}),
    ("!@skip compiler bug: known", {"skip": "compiler bug: known"}),
    # DIRECTIVE-3 Arguments of error_stop.
    ("!@error_stop", {"is_error_stop": True}),
    ("!@error_stop code=3", {"is_error_stop": True, "error_stop_code": 3}),
    ("!@error_stop code=-1", {"is_error_stop": True, "error_stop_code": -1}),
    ('!@error_stop message="a b"', {"is_error_stop": True, "error_stop_message": "a b"}),
    ('!@error_stop message=" code=4 ""x"" ! " code=3',
     {"is_error_stop": True, "error_stop_code": 3, "error_stop_message": ' code=4 "x" ! '}),
    ('!@error_stop code=3   message="it\'s"',
     {"is_error_stop": True, "error_stop_code": 3, "error_stop_message": "it's"}),
    # DIRECTIVE-5 Conditions.
    ("!@x_fail compiler=ifx: reason: more", {"x_fail": "reason: more", "x_fail_compiler": "ifx"}),
    ("!@skip compiler=gfortran: reason", {"skip": "reason", "skip_compiler": "gfortran"}),
    # DIRECTIVE-9 Several directives.
    ("!@x_fail compiler=ifx: a\n!@error_stop code=2\n!@skip compiler=gfortran: b", {
        "x_fail": "a", "x_fail_compiler": "ifx", "skip": "b", "skip_compiler": "gfortran",
        "is_error_stop": True, "error_stop_code": 2,
    }),
    # DIRECTIVE-7 Descriptions.
    ("!> First line.\n!> Second line.", {"description": "First line."}),
    ("!>First", {"description": "First"}),
    ("! comment\n!@skip a\n!> Text ! & \"\n! comment", {"description": 'Text ! & "', "skip": "a"}),
    ("! comment", {}),
    ("!> Other\n\n! comment", {}),
    ("!>", {}),
])
def test_directives(tmp_path: Path, directive: str, values: dict[str, object]) -> None:
    """
    DIRECTIVE-1 to DIRECTIVE-9 The directives and the description are read.
    """
    test = discover_directives(tmp_path, directive)

    # All other values are those of a test without comments.
    required: dict[str, object] = {
        "description": None, "skip": None, "skip_compiler": None, "x_fail": None, "x_fail_compiler": None,
        "is_error_stop": False, "error_stop_code": None, "error_stop_message": None, **values,
    }
    assert {name: getattr(test, name) for name in required} == required


@pytest.mark.parametrize(("procedure", "comments", "code"), [
    ("test_error_stop_x", "", None),
    ("test_x_Error_Stop", "", None),
    ("test_error_stop_x", "!@error_stop code=3", 3),
])
def test_error_stop_name(tmp_path: Path, procedure: str, comments: str, code: int | None) -> None:
    """
    DIRECTIVE-8 The name of the procedure replaces the directive.
    """
    test = discover_directives(tmp_path, comments, procedure)
    assert (test.is_error_stop, test.error_stop_code) == (True, code)


@pytest.mark.parametrize(("directive", "text"), [
    # DIRECTIVE-4 No reason.
    ("!@x_fail", "reason"),
    ("!@skip  ", "reason"),
    ("!@skip compiler=ifx: ", "compiler="),
    # DIRECTIVE-5 Wrong conditions.
    ("!@x_fail compiler=gfotran: reason", "compiler="),
    ("!@x_fail compiler=ifx reason", "compiler="),
    ("!@x_fail compiler=ifx:reason", "compiler="),
    ("!@x_fail compiler = ifx: reason", "compiler="),
    ("!@x_fail Compiler=ifx: reason", "compiler="),
    ("!@x_fail compiler=ifx,gfortran: reason", "compiler="),
    # DIRECTIVE-6 Unknown directives.
    ("!@xfail reason", "xfail"),
    ("!@Skip reason", "Skip"),
    ("!@skip: reason", "skip:"),
    ("!@ skip reason", "directive"),
    ("!@", "directive"),
    # DIRECTIVE-3 Wrong arguments.
    ("!@error_stop because", "error_stop"),
    ("!@error_stop code=", "error_stop"),
    ("!@error_stop code=a", "error_stop"),
    ("!@error_stop code=3x", "error_stop"),
    ("!@error_stop code=3 code=3", "error_stop"),
    ("!@error_stop code=99999999999", "error_stop"),
    ("!@error_stop code=3, message=\"a\"", "error_stop"),
    ("!@error_stop message=a", "error_stop"),
    ("!@error_stop message='a'", "error_stop"),
    ('!@error_stop message="a', "error_stop"),
    ('!@error_stop message=""', "error_stop"),
    ('!@error_stop message="a"code=3', "error_stop"),
    ("!@error_stop compiler=ifx", "error_stop"),
    # DIRECTIVE-11 Another form.
    ("!> @skip reason", "!@skip"),
    ("! @x_fail reason", "!@x_fail"),
    ("!!@error_stop", "!@error_stop"),
])
def test_wrong_directive(tmp_path: Path, directive: str, text: str) -> None:
    """
    DIRECTIVE-3 to DIRECTIVE-6, DIRECTIVE-11 A wrong directive is an error with its line.
    """
    body = f"! comment\n{directive}\nsubroutine test_a()\nend"
    check_problem(discover(tmp_path, test_a=in_module(body)).errors, 5, text)


@pytest.mark.parametrize("directives", [
    "!@skip a\n!@skip b",
    "!@x_fail compiler=ifx: a\n!@x_fail compiler=gfortran: b",
    "!@error_stop\n!@error_stop",
])
def test_repeated_directive(tmp_path: Path, directives: str) -> None:
    """
    DIRECTIVE-10 The same directive is allowed only once.
    """
    discovery = discover(tmp_path, test_a=in_module(f"{directives}\nsubroutine test_a\nend"))
    check_problem(discovery.errors, 5, "more than once")


@pytest.mark.parametrize(("body", "line"), [
    ("!@skip a\n\nsubroutine test_a\nend", 4),
    ("!@skip a\nsubroutine helper\nend\nsubroutine test_a\nend", 4),
    ("!@skip a\ninteger function helper()\nend\nsubroutine test_a\nend", 4),
    ("subroutine test_a\n!@skip a\nend", 5),
    ("subroutine test_a !@skip a\nend", 4),
    ("subroutine test_a & !@skip a\n()\nend", 4),
    ("subroutine test_a &\n!@skip a\n()\nend", 5),
    ("subroutine test_a\nend\n!@skip a", 6),
    ("subroutine test_a\nend\n!@skip a\nsubroutine test_b(x)\nend", 6),
    ("subroutine helper\ncontains\n!@skip a\nsubroutine test_a\nend\nend\nsubroutine test_b\nend", 6),
    ("subroutine helper\n!@skip a\nend; subroutine test_a\nend", 5),
])
def test_directive_without_test(tmp_path: Path, body: str, line: int) -> None:
    """
    DIRECTIVE-11 A directive that belongs to no test is an error.
    """
    check_problem(discover(tmp_path, test_a=in_module(body)).errors, line, "does not belong to a test")
