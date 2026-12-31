"""
Tests of the README: its files are built and run, and its outputs are compared with the real ones.

The compiler is taken from the environment variable FC (default: gfortran).
"""

import os
import re
import subprocess
from pathlib import Path

import pytest
from projects import (
    COMMAND_TIMEOUT_SECONDS, COMPILER, PYTHON_ROOT, configure, create_environment, decode, get_command, run_fortest,
    run_tool, use_local_library,
)

README: str = (PYTHON_ROOT.parent / "README.md").read_text(encoding="utf-8")

# Code blocks by the line before them, without quotation marks and the colon at its end.
BLOCKS: dict[str, str] = {
    title.replace("`", ""): text
    for title, text in re.findall(r"^([^\n]+):\n\n```\w*\n(.*?)^```$", README, re.M | re.S)
}

# Outputs of the example, and of the same example with a wrong expected value.
OUTPUTS: list[str] = re.findall(r"^```text\n(.*?)^```$", README, re.M | re.S)

TEST_FILE: str = "test/test_division.f90"
AUTO_TESTS_OFF: str = "Addition to fpm.toml for auto-tests = false"


def create_project(directory: Path, *names: str) -> Path:
    """
    Write the example of the README with additional files of it, and return its directory.
    """
    for name in [TEST_FILE, "src/division.f90", *names]:
        (directory / name).parent.mkdir(parents=True, exist_ok=True)
        (directory / name).write_text(BLOCKS[name], encoding="utf-8")
    return directory


def get_test_output(*command: str | Path, directory: Path, exit_code: int = 0) -> str:
    """
    Run a command, check its exit code, and return the standard output of the main program.
    """
    completed = subprocess.run(
        list(map(str, command)), cwd=directory, env=create_environment(NO_COLOR="1"),
        capture_output=True, timeout=COMMAND_TIMEOUT_SECONDS,
    )
    output: str = decode(completed.stdout)
    assert completed.returncode == exit_code, output + decode(completed.stderr)

    # The build system may write before the main program. The first heading follows an empty line.
    start = re.search(r"^\n(?=test_\w+\.test_\w+(: .*)?$)", output, re.M)
    assert start is not None, output
    return output[start.start():]


def test_example_with_fpm(tmp_path: Path) -> None:
    """
    The project for fpm works as it is shown, and with a registered main program.
    """
    project: Path = create_project(tmp_path, "fpm.toml")
    use_local_library(project)
    assert get_test_output(*get_command(), directory=project) == OUTPUTS[0]

    # The main program can be started by fpm, also with options.
    run_tool(project, "fpm", "test")
    command: str = BLOCKS["With fpm"].strip()
    assert command == "fpm test fortest_main -- --filter by_zero"
    assert "\nTotal: 1\n" in get_test_output(*command.split(), directory=project)

    # Switch off the automatic tests.
    with (project / "fpm.toml").open("a", encoding="utf-8") as file:
        file.write("\n" + BLOCKS[AUTO_TESTS_OFF])
    assert get_test_output(*get_command(), directory=project) == OUTPUTS[0]


def test_example_with_cmake(tmp_path: Path) -> None:
    """
    The project for CMake works as it is shown.
    """
    project: Path = create_project(tmp_path, "CMakeLists.txt")
    run_tool(project, *get_command("generate", "test/"))
    configure(project, "build", *use_local_library(project))
    assert run_fortest(project).exit_code == 0
    assert get_test_output(project / "build" / "fortest_main", directory=project) == OUTPUTS[0]
    name, *options = BLOCKS["With CMake"].split()
    assert "\nTotal: 1\n" in get_test_output(project / name, *options, directory=project)


def test_failing_example(tmp_path: Path) -> None:
    """
    The output of a failing test is the real one, and the commands for CI notice the failure.
    """
    project: Path = create_project(tmp_path, "fpm.toml")
    use_local_library(project)
    assert BLOCKS["Run these commands in CI"] == "fortest generate --check --strict test/\nfortest\n"

    # The main program is missing, and then exists.
    check: list[str] = ["generate", "--check", "--strict", "test/"]
    assert run_fortest(project, *check).exit_code == 1
    text: str = BLOCKS[TEST_FILE]
    assert text.count("divide(7, 2), 3") == 1
    (project / TEST_FILE).write_text(text.replace("divide(7, 2), 3", "divide(7, 2), 4"), encoding="utf-8")
    assert get_test_output(*get_command(), directory=project, exit_code=1) == OUTPUTS[1]
    assert run_fortest(project, *check).exit_code == 0


def test_example_of_features(tmp_path: Path) -> None:
    """
    The example with all assertions and directives has the results that the README describes.
    """
    project: Path = create_project(tmp_path, "fpm.toml", "test/test_features.f90")
    use_local_library(project)
    assert run_fortest(project, "--strict", "--filter", "test_features.", "--report", "report.tsv").exit_code == 0
    rows: list[list[str]] = [line.split("\t") for line in (project / "report.tsv").read_text().splitlines()[1:]]
    assert {row[0].removeprefix("test_features."): row[1] for row in rows} == {
        "test_assertions": "PASS",
        "test_large_file": "SKIP",
        "test_license": "SKIP",
        "test_rounding": "X_FAIL",
        "test_compiler": "SKIP" if COMPILER == "ifx" else "PASS",
    }


def test_example_with_matrix(tmp_path: Path) -> None:
    """
    The output of the example with a two-dimensional array is the real one.
    """
    project: Path = create_project(tmp_path, "fpm.toml", "test/test_matrix.f90")
    use_local_library(project)
    output: str = get_test_output(
        *get_command("--filter", "test_matrix."), directory=project, exit_code=1
    )
    assert output.startswith(OUTPUTS[2] + "\nResults\n")


def test_version() -> None:
    """
    All commands and files of the README use the version of this checkout.
    """
    version: str = re.search(r'^version = "(.*)"', (PYTHON_ROOT.parent / "fpm.toml").read_text(), re.M)[1]
    assert set(re.findall(r'(?:git@|GIT_TAG |tag = ")(\S+?)(?:#|"|$)', README, re.M)) == {f"v{version}"}


@pytest.mark.parametrize("path", re.findall(r"\]\((?!http)([^)#]+)\)", README))
def test_links(path: str) -> None:
    """
    The linked files exist.
    """
    assert os.path.exists(PYTHON_ROOT.parent / path)
