"""
Module providing the build of the main program and its execution by the build system.
"""

# The command may return 0 only if the tests of the directory have been run to the end.
# Everything that is missing or unclear is therefore a BuildError.

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from fortest.process import TimeLimitExceeded, run_program

# Name of the main program as a target of the build system.
_PROGRAM_NAME: str = "fortest_main"

# Start of the line in which fpm shows the location of the executable.
_LOCATION_LABEL: str = "fortest-executable:"

# The first CMakeLists.txt of a project must contain a literal call of project().
_PROJECT_CALL: re.Pattern[str] = re.compile(rb"^[ \t]*project[ \t]*\(", re.IGNORECASE | re.MULTILINE)

# Properties of CTest with which a test is not run, or its exit code is not its result.
_UNSAFE_PROPERTIES: tuple[str, ...] = (
    "DISABLED", "WILL_FAIL", "SKIP_RETURN_CODE", "SKIP_REGULAR_EXPRESSION", "PASS_REGULAR_EXPRESSION",
)

# Arguments of the main program with which the tests are not run, or a stop looks like a success.
_UNSAFE_ARGUMENTS: tuple[str, ...] = ("--list", "--no-isolation")

_ADD_TEST_ADVICE: str = (
    "Register the main program in CMakeLists.txt:\n"
    "    enable_testing()\n"
    f"    add_test(NAME {_PROGRAM_NAME} COMMAND {_PROGRAM_NAME})"
)
_FPM_ADVICE: str = (
    "If automatic tests are switched off, register the main program in fpm.toml:\n"
    "    [[test]]\n"
    f'    name = "{_PROGRAM_NAME}"\n'
    '    source-dir = "test"\n'
    f'    main = "{_PROGRAM_NAME}.f90"'
)


class BuildError(Exception):
    """
    Problem because of which the tests cannot be run.
    """


@dataclass(frozen=True)
class Project:
    """
    Project of a build system.

    Attributes
    ----------
    directory : Path
        Absolute path of its directory
    is_fpm : bool
        Whether fpm is used. Otherwise, CMake is used
    """
    directory: Path
    is_fpm: bool


@dataclass(frozen=True)
class RunOptions:
    """
    Options of the build and of the execution.

    Attributes
    ----------
    time_limit : float
        Limit for the execution in seconds
    build_arguments : list[str]
        Additional arguments for fpm
    build_directory : Path
        Absolute path of the build directory of CMake
    program_arguments : list[str]
        Arguments for the main program, except for --list and --report
    is_list : bool
        Whether to show the names of the tests instead of running them
    report_path : Path | None
        Absolute path of the report
    is_verbose : bool
        Whether to show the commands
    """
    time_limit: float
    build_arguments: list[str] = field(default_factory=list)
    build_directory: Path = Path("build")
    program_arguments: list[str] = field(default_factory=list)
    is_list: bool = False
    report_path: Path | None = None
    is_verbose: bool = False


def find_project(directory: Path) -> Project | None:
    """
    Find the project that contains a directory.

    Parameters
    ----------
    directory : Path
        Directory of the tests

    Returns
    -------
    Project | None
        Nearest project, or None if there is none
    """
    start: Path = directory.absolute().resolve()
    for candidate in [start, *start.parents]:
        if (candidate / "fpm.toml").is_file():
            return Project(candidate, True)
        try:
            if _PROJECT_CALL.search((candidate / "CMakeLists.txt").read_bytes()):
                return Project(candidate, False)
        except OSError:
            continue
    return None


def _show_command(command: list[str], options: RunOptions) -> None:
    """
    Show a command if the user wants to see it.
    """
    if options.is_verbose:
        print("$ " + (subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)))


def _find_tool(name: str) -> str:
    """
    Get the path of a program of the build system.

    Raises
    ------
    BuildError
        If it is not installed
    """
    path: str | None = shutil.which(name)
    if path is None:
        raise BuildError(f"{name} is not found. Install it, or add its directory to PATH")
    return path


def find_executable(output: bytes, directory: Path) -> Path:
    """
    Read the location of the main program from the output of fpm.

    Parameters
    ----------
    output : bytes
        Standard output of fpm
    directory : Path
        Directory to which the location refers

    Returns
    -------
    Path
        Existing file

    Raises
    ------
    BuildError
        If the output does not have exactly one location, or if the file does not exist
    """
    # Names of files have the encoding of the system, which is not UTF-8 on Windows.
    text: str = output.decode("mbcs", "replace") if os.name == "nt" else os.fsdecode(output)
    locations: list[str] = [
        line.removeprefix(_LOCATION_LABEL).strip().strip('"')
        for line in text.split("\n") if line.startswith(_LOCATION_LABEL)
    ]
    if len(locations) != 1 or not locations[0]:
        raise BuildError(f"fpm has not shown the location of {_PROGRAM_NAME} exactly once. {_FPM_ADVICE}")
    path: Path = directory / locations[0]
    if not path.is_file():
        raise BuildError(f"the executable {path} does not exist")
    return path


def _check_names(command: list[str], directory: Path, environment: dict[str, str] | None,
                 names: list[str], options: RunOptions) -> str | None:
    """
    Compare the tests of a main program with those that were found.

    Parameters
    ----------
    command : list[str]
        Command that starts the main program
    directory : Path
        Working directory
    environment : dict[str, str] | None
        Environment, or None for the present one
    names : list[str]
        Names of the tests that were found
    options : RunOptions
        Options

    Returns
    -------
    str | None
        Description of the difference, or None if the names are the same
    """
    command = [*command, "--list"]
    _show_command(command, options)
    shown: str = subprocess.list2cmdline(command)
    try:
        exit_code, output = run_program(
            command, directory, options.time_limit, environment, is_captured=True, is_shown=False
        )
    except TimeLimitExceeded:
        return f"{shown} has not ended within {options.time_limit:g} seconds"
    except OSError as error:
        return f"{shown} cannot be started: {error.strerror}"
    if exit_code != 0:
        return f"{shown} has failed with exit code {exit_code}"

    # Show one example for each kind of difference.
    listed: list[str] = output.decode("utf-8", "replace").splitlines()
    if listed == names:
        return None
    differences: list[str] = [f"it has {len(listed)} tests, but {len(names)} were found"]
    if missing := [name for name in names if name not in listed]:
        differences.append(f"it does not have {missing[0]}")
    if unknown := [name for name in listed if name not in names]:
        differences.append(f"it also has {unknown[0]}")
    if not missing and not unknown:
        differences.append("the order or the number of the names is different")
    return f"{shown} shows other tests: " + "; ".join(differences)


def _create_name_error(problem: str, directory: Path) -> BuildError:
    """
    Create the error for a main program with other tests.
    """
    return BuildError(
        f"{problem}.\nCheck which file is built as {_PROGRAM_NAME}."
        f" It must be {directory / f'{_PROGRAM_NAME}.f90'}, together with the test files next to it"
    )


@contextmanager
def _create_temporary_directory() -> Iterator[Path]:
    """
    Create a directory, and delete it with everything that it contains.
    """
    directory = Path(tempfile.mkdtemp(prefix="fortest-")).absolute()
    try:
        yield directory
    finally:
        # Programs that have just been stopped may keep their files for a moment.
        for _ in range(50):
            shutil.rmtree(directory, ignore_errors=True)
            if not directory.exists():
                break
            time.sleep(0.1)
        else:
            print(f"Warning: the temporary directory {directory} cannot be deleted", file=sys.stderr)


def _run_with_fpm(project: Project, directory: Path, names: list[str], options: RunOptions) -> int:
    """
    Build the main program with fpm, and run it. See run_tests.
    """
    # With this runner, fpm shows the location of the executable instead of starting it.
    command: list[str] = [
        _find_tool("fpm"), "test", _PROGRAM_NAME, *options.build_arguments, "--runner", f"echo {_LOCATION_LABEL}",
    ]
    _show_command(command, options)
    exit_code, output = run_program(command, project.directory, is_captured=True)
    if exit_code != 0:
        raise BuildError(f"the build has failed (exit code {exit_code} of fpm)")
    executable: str = str(find_executable(output, project.directory))
    if problem := _check_names([executable], project.directory, None, names, options):
        raise _create_name_error(problem, directory)

    # The report shows whether the program has reached its end.
    with _create_temporary_directory() as temporary_directory:
        report_path: Path = options.report_path or temporary_directory / "report.tsv"
        command = [
            executable, "--work-directory", str(temporary_directory), "--report", str(report_path),
            *options.program_arguments, *(["--list"] if options.is_list else []),
        ]
        _show_command(command, options)
        try:
            exit_code, _ = run_program(command, project.directory, options.time_limit)
        except TimeLimitExceeded:
            print(
                f"\nError: the tests were stopped after {options.time_limit:g} seconds (--timeout)."
                " The last name shown above is the test that was running."
                "\nThere are no counts, and no report is written.",
                file=sys.stderr,
            )
            return 1
        if exit_code == 0 and not options.is_list and not report_path.is_file():
            raise BuildError(
                "the main program has ended before its end, although its exit code is 0."
                " A test may have called stop"
            )
        return exit_code


def _read_registered_tests(ctest: str, options: RunOptions) -> list[dict]:
    """
    Get the tests that CTest knows.

    Raises
    ------
    BuildError
        If CTest fails, or if its output is not understood
    """
    command: list[str] = [ctest, "--show-only=json-v1"]
    _show_command(command, options)
    exit_code, output = run_program(command, options.build_directory, is_captured=True, is_shown=False)
    try:
        if exit_code != 0:
            raise ValueError(f"exit code {exit_code}")
        tests = json.loads(output)["tests"]
        return [{**test, "properties": {item["name"]: item["value"] for item in test.get("properties", [])}}
                for test in tests]
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise BuildError(f"ctest --show-only=json-v1 has failed. It needs CMake 3.14 or newer: {error}") from error


def _check_registration(ctest: str, directory: Path, names: list[str], options: RunOptions) -> None:
    """
    Check that CTest runs the main program with the tests that were found.

    Raises
    ------
    BuildError
        If no registered test does this
    """
    # CTest knows the command only if the executable exists. A launcher may precede it.
    problems: list[str] = []
    for test in _read_registered_tests(ctest, options):
        command: list[str] = test.get("command", [])
        if not any(Path(part).name in (_PROGRAM_NAME, f"{_PROGRAM_NAME}.exe") for part in command):
            continue
        properties: dict = test["properties"]
        if unsafe := [name for name in _UNSAFE_PROPERTIES if properties.get(name)]:
            problems.append(f"the test {test['name']} has the property {unsafe[0]}, which could hide a failure")
            continue
        if unsafe := [argument for argument in _UNSAFE_ARGUMENTS if argument in command]:
            problems.append(f"the test {test['name']} has the argument {unsafe[0]}, which could hide a failure")
            continue

        # Start the program as CTest does.
        variables: dict[str, str] = dict(item.partition("=")[::2] for item in properties.get("ENVIRONMENT", []))
        problem: str | None = _check_names(
            command, Path(properties.get("WORKING_DIRECTORY", options.build_directory)),
            {**os.environ, **variables}, names, options,
        )
        if problem is None:
            return
        problems.append(problem)
    if problems:
        raise _create_name_error("\n".join(problems), directory)
    raise BuildError(f"CTest does not run {_PROGRAM_NAME}. {_ADD_TEST_ADVICE}")


def _run_with_cmake(directory: Path, names: list[str], options: RunOptions) -> int:
    """
    Build all targets with CMake, and run the tests with CTest. See run_tests.
    """
    command: list[str] = [_find_tool("cmake"), "--build", str(options.build_directory)]
    ctest: str = _find_tool("ctest")
    _show_command(command, options)
    exit_code, _ = run_program(command, options.build_directory)
    if exit_code != 0:
        raise BuildError(f"the build has failed (exit code {exit_code} of CMake)")

    # CTest applies the limit to each of its tests.
    _check_registration(ctest, directory, names, options)
    command = [ctest, "--output-on-failure", "--no-tests=error", "--timeout", f"{options.time_limit:.15g}"]
    _show_command(command, options)
    exit_code, _ = run_program(command, options.build_directory)
    return 0 if exit_code == 0 else 1


def run_tests(project: Project, directory: Path, names: list[str], options: RunOptions) -> int:
    """
    Build the main program with the build system of the project, and run the tests.

    Parameters
    ----------
    project : Project
        Project that contains the tests
    directory : Path
        Directory of the tests, for messages
    names : list[str]
        Names of the tests that must be run, in their order
    options : RunOptions
        Options

    Returns
    -------
    int
        Exit code: 0 only if the tests have been run to the end and succeeded

    Raises
    ------
    BuildError
        If the tests cannot be built, or if other tests would be run
    """
    try:
        if project.is_fpm:
            return _run_with_fpm(project, directory, names, options)
        return _run_with_cmake(directory, names, options)
    except OSError as error:
        raise BuildError(f"a program cannot be started: {error}") from error
