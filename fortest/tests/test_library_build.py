"""
Tests of the files of the Fortran library and of its installation with CMake.

The compiler is taken from the environment variable FC (default: gfortran).
"""

import re
from pathlib import Path

from projects import COMPILER, LIBRARY_DIRECTORY, configure, run_tool

# Modules of the library.
MODULES: set[str] = {
    "fortest_ansi", "fortest_assertions", "fortest_comparison", "fortest_runner", "fortest_state",
}


def test_one_module_per_file() -> None:
    """
    Every module of the design has its own file, which is named after it.
    """
    modules: dict[str, list[str]] = {
        path.name: re.findall(r"^module (\w+)$", path.read_text(encoding="utf-8"), re.M)
        for path in (LIBRARY_DIRECTORY / "src").iterdir()
    }
    assert modules == {f"module_{name}.f90": [name] for name in MODULES}


def test_installation(tmp_path: Path) -> None:
    """
    COMPAT-1 The installed library is complete, and has the name fortest::assertions.
    """
    # Install the library.
    (tmp_path / "CMakeLists.txt").write_text(
        "cmake_minimum_required(VERSION 3.15)\nproject(sample LANGUAGES Fortran)\n"
        f'add_subdirectory("{LIBRARY_DIRECTORY.as_posix()}" library)\n'
    )
    configure(tmp_path)
    run_tool(tmp_path, "cmake", "--build", "build")
    run_tool(tmp_path, "cmake", "--install", "build", "--prefix", "installed")

    # The sources and the module files of all modules are installed.
    installed: Path = tmp_path / "installed" / "include" / "fortest"
    assert {path.name for path in installed.iterdir() if path.suffix != ".smod"} == {
        *(f"module_{name}.f90" for name in MODULES), *(f"{name}.mod" for name in MODULES),
    }

    # A program can be built with the installed files only.
    (tmp_path / "main.f90").write_text(
        'program main\nuse fortest_assertions\ncall assert_equal(1, 1, "one")\ncall print_summary()\nend program\n'
    )
    library: Path = next((tmp_path / "installed").rglob("libfortest-assertions.a"))
    run_tool(tmp_path, COMPILER, f"-I{installed}", "main.f90", library, "-o", "main.exe")
    run_tool(tmp_path, tmp_path / "main.exe")
    assert "fortest::assertions" in next((tmp_path / "installed").rglob("*-targets.cmake")).read_text()
