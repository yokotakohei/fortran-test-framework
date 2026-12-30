"""
Tests of the projects in the directory examples, and of a test file for version 0.1.0.

The compiler is taken from the environment variable FC (default: gfortran).
"""

# The examples download the published library. The tests use copies of them with the
# library of this checkout instead.

import os
import re
import shutil
from pathlib import Path

import pytest
from projects import (
    COMPILER, FPM_MANIFEST, LIBRARY_DIRECTORY, PYTHON_ROOT, configure, copy_library,
    run_fortest, run_tool, use_local_library,
)

EXAMPLES: Path = PYTHON_ROOT.parent / "examples"
NAMES: list[str] = ["cmake", "fpm", "make"]

# Results of all examples.
RESULTS: dict[str, str] = {
    "test_add_integers": "PASS",
    "test_multiply_real": "PASS",
    "test_is_positive": "PASS",
    "test_divide_integer": "PASS",
    "test_zero_division": "PASS",
    "test_exit_code_of_zero_division": "X_FAIL" if COMPILER == "ifx" else "PASS",
}


def copy_example(name: str, directory: Path) -> Path:
    """
    Copy an example without the files of a build, and return the directory of the copy.
    """
    return Path(shutil.copytree(EXAMPLES / name, directory / name, ignore=shutil.ignore_patterns("build")))


def read_results(report_path: Path) -> dict[str, str]:
    """
    Read the result of each test from a report.
    """
    rows: list[list[str]] = [line.split("\t") for line in report_path.read_text().splitlines()[1:]]
    return {row[0].removeprefix("test_module_sample."): row[1] for row in rows}


def test_same_sources() -> None:
    """
    The examples differ only in the files of the build system.
    """
    for path in ["src/module_sample.f90", "test/test_module_sample.f90", "test/fortest_main.f90"]:
        assert len({(EXAMPLES / name / path).read_bytes() for name in NAMES}) == 1


@pytest.mark.parametrize("name", NAMES)
def test_generated_file(name: str) -> None:
    """
    GENERATE-4, GENERATE-10 The main program in the repository is current, and there are no warnings.
    """
    result = run_fortest(EXAMPLES / name, "generate", "--check", "--strict", "test/")
    assert result.exit_code == 0


def test_version_of_the_library() -> None:
    """
    The examples use the version of this checkout.
    """
    version: str = re.search(r'^version = "(.*)"', (PYTHON_ROOT.parent / "fpm.toml").read_text(), re.M)[1]
    assert f'tag = "v{version}"' in (EXAMPLES / "fpm" / "fpm.toml").read_text()
    assert f"GIT_TAG v{version}\n" in (EXAMPLES / "cmake" / "CMakeLists.txt").read_text()


def test_fpm_example(tmp_path: Path) -> None:
    """
    GENERATE-8 The example runs with fpm alone, and with fortest.
    """
    project: Path = copy_example("fpm", tmp_path)
    use_local_library(project)
    run_tool(project, "fpm", "test")
    assert run_fortest(project, "--strict", "--report", "report.tsv").exit_code == 0
    assert read_results(project / "report.tsv") == RESULTS


def test_cmake_example(tmp_path: Path) -> None:
    """
    GENERATE-8 The example runs with CMake alone, and with fortest.
    """
    project: Path = copy_example("cmake", tmp_path)
    configure(project, "build", *use_local_library(project))
    run_tool(project, "cmake", "--build", "build")
    run_tool(project / "build", "ctest", "--no-tests=error")
    assert run_fortest(project, "--strict").exit_code == 0

    # CTest does not show the results of the single tests.
    run_tool(project, project / "build" / "fortest_main", "--report", "report.tsv")
    assert read_results(project / "report.tsv") == RESULTS


@pytest.mark.skipif(os.name == "nt", reason="the Makefile needs a POSIX shell")
def test_make_example(tmp_path: Path) -> None:
    """
    GENERATE-8 The example runs with make alone.
    """
    project: Path = copy_example("make", tmp_path)
    options: list[str] = [f"FORTEST_DIR={LIBRARY_DIRECTORY / 'src'}", f"FC={COMPILER}"]
    if COMPILER == "ifx":
        options += ["FFLAGS=", "MODULE_FLAG=-module"]
    run_tool(project, "make", "test", *options)
    run_tool(project, "./build/fortest_main", "--report", "report.tsv")
    assert read_results(project / "report.tsv") == RESULTS

    # The files can also be compiled at the same time.
    run_tool(project, "make", "clean")
    run_tool(project, "make", "--jobs=4", "test", *options)


def test_file_for_version_0_1_0(tmp_path: Path) -> None:
    """
    COMPAT-3 The unchanged test file of version 0.1.0 runs, and only its two wrong tests fail.
    """
    # The file is not regenerated from the examples, which have changed since that version.
    (tmp_path / "test").mkdir()
    shutil.copy(PYTHON_ROOT / "tests" / "version_0_1_0" / "test_module_sample.f90", tmp_path / "test")
    shutil.copytree(EXAMPLES / "fpm" / "src", tmp_path / "src")
    copy_library(tmp_path / "library")
    (tmp_path / "fpm.toml").write_text(FPM_MANIFEST)
    assert run_fortest(tmp_path, "--report", "report.tsv").exit_code == 1
    assert read_results(tmp_path / "report.tsv") == {
        "test_add_integers": "PASS",
        "test_multiply_real": "PASS",
        "test_multiply_real_fail": "FAIL",
        "test_divide_integer": "PASS",
        "test_error_stop_divide_integer_zero_division": "PASS",
        "test_divide_integer_zero_division_fail": "ERROR",
        "test_logical_operations": "PASS",
    }
