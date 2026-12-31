"""
Tests of the fortest command (COMMAND) with the real fpm and CMake.

The compiler is taken from the environment variable FC (default: gfortran).
"""

# A failure that is reported as a success is the worst defect. Therefore, every way in
# which something else than the tests of the directory could be run has its own case.

import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import pytest
from projects import (
    ADD_TEST, COMMAND_TIMEOUT_SECONDS, COMPILER, ENDLESS, FAILING, FPM_MANIFEST, LIBRARY_DIRECTORY, PASSING,
    configure, create_cmake_project, create_environment, create_fpm_project, decode, get_command,
    run_fortest, run_tool, write_tests,
)

from fortest import __version__
from fortest.build import BuildError, find_executable


def choose_unusual_name() -> str:
    """
    Choose a name of a directory with blanks and characters that are not ASCII.
    """
    # Fortran programs on Windows can only open paths in the code page of the system.
    name: str = "it's a テスト"
    if os.name == "nt":
        try:
            name.encode("mbcs")
        except UnicodeEncodeError:
            return "it's a tést"
    return name


UNUSUAL_NAME: str = choose_unusual_name()

# Text of the main program after all tests have been run.
RESULTS: str = "Results"

# Reason why a case is not run on Windows.
ONLY_POSIX: pytest.MarkDecorator = pytest.mark.skipif(os.name == "nt", reason="needs a POSIX system")


def stop_processes(directory: Path) -> list[str]:
    """
    Stop the programs whose command line contains a directory, and return the command lines.
    """
    if os.name == "nt":
        # A file cannot be deleted while it is executed.
        running: list[str] = []
        for path in directory.rglob("*.exe"):
            try:
                path.unlink()
            except PermissionError:
                running.append(str(path))
        return running
    completed = subprocess.run(["ps", "-A", "-o", "pid=,args="], capture_output=True, check=True)
    processes: list[str] = [line for line in decode(completed.stdout).splitlines() if f"{directory}{os.sep}" in line]
    for process in processes:
        os.kill(int(process.split()[0]), signal.SIGKILL)
    return processes


def check_nothing_remains(directory: Path) -> None:
    """
    Check that no process and no temporary file of a run in the directory remains.
    """
    assert stop_processes(directory) == []
    assert list(directory.rglob("fortest-20*")) == []

    # fpm may leave files of its own.
    assert list((directory / "temporary").glob("fortest-*")) == []


@contextmanager
def start_fortest(
    directory: Path, output_path: Path, *arguments: str, **variables: str
) -> Iterator[subprocess.Popen]:
    """
    Start the command, and stop it at the end if it is still running.

    Parameters
    ----------
    directory : Path
        Working directory
    output_path : Path
        File for both outputs. A pipe would never end if the command left a process behind
    *arguments : str
        Arguments
    **variables : str
        Additional environment variables

    Yields
    ------
    subprocess.Popen
        Command
    """
    # A shell that starts pytest in the background makes it ignore Ctrl+C, and children inherit this.
    options: dict = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
        else {"preexec_fn": lambda: signal.signal(signal.SIGINT, signal.SIG_DFL)}
    )
    with output_path.open("wb") as file:
        process = subprocess.Popen(
            get_command(*arguments), cwd=directory, env=create_environment(**variables),
            stdout=file, stderr=subprocess.STDOUT, **options,
        )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=30)
        print(decode(output_path.read_bytes())[-5000:])


def wait_until(condition: Callable[[], bool], process: subprocess.Popen) -> None:
    """
    Wait until a condition holds while a process is running.
    """
    end: float = time.monotonic() + COMMAND_TIMEOUT_SECONDS / 2
    while not condition():
        assert process.poll() is None, "the command has ended too early"
        assert time.monotonic() < end, "the command has not reached the expected state"
        time.sleep(0.05)


@pytest.fixture
def temporary(tmp_path: Path) -> dict[str, str]:
    """
    Create a directory for temporary files, and return the variables that select it.
    """
    (tmp_path / "temporary").mkdir()
    return {name: str(tmp_path / "temporary") for name in ["TMPDIR", "TEMP", "TMP"]}


# Results and exit codes with both build systems.

ERROR_STOP: str = "subroutine test_stop()\ncall assert_true(.true., \"a\")\nerror stop 3\nend subroutine\n"
NO_ASSERTION: str = "subroutine test_empty()\nend subroutine\n"

RESULT_CASES: dict[str, tuple[str, int, str]] = {
    "pass": (PASSING, 0, "PASS"),
    "fail": (PASSING + FAILING, 1, "FAIL"),
    "error": (ERROR_STOP + PASSING, 1, "ERROR"),
    "plain_stop": (ERROR_STOP.replace("error stop 3", "stop"), 1, "ERROR"),
    "expected_stop": (f"!@error_stop code=3\n{ERROR_STOP}", 0, "PASS"),
    "x_fail": (f"!@x_fail known\n{FAILING.strip()}\n", 0, "X_FAIL"),
    "x_pass": (f"!@x_fail known\n{PASSING.strip()}\n", 1, "X_PASS"),
    "only_skip": (f"!@skip reason\n{FAILING.strip()}\n", 0, "SKIP"),
    "no_assertion": (NO_ASSERTION, 1, "FAIL"),
}


@pytest.mark.parametrize("name", RESULT_CASES)
def test_results_with_fpm(tmp_path: Path, temporary: dict[str, str], name: str) -> None:
    """
    COMMAND-1, COMMAND-2, COMMAND-7 The exit code is that of the main program.
    """
    procedures, exit_code, label = RESULT_CASES[name]
    project = create_fpm_project(tmp_path / "project", procedures)
    result = run_fortest(project, **temporary)

    assert result.exit_code == exit_code

    # Only a test that did not pass is listed at the end, but every test is counted.
    results: str = result.output[result.output.index(f"\n{RESULTS}\n"):]
    assert re.findall(r"^\[([A-Z_]+)\] test_sample\.", results, re.M) == ([] if label == "PASS" else [label])
    assert f"\n{label}: 1\n" in results
    assert re.search(r"fpm .*project", result.output)
    check_nothing_remains(tmp_path)


@pytest.mark.parametrize("name", ["pass", "fail", "error", "x_fail", "only_skip"])
def test_results_with_cmake(tmp_path: Path, temporary: dict[str, str], name: str) -> None:
    """
    COMMAND-1, COMMAND-2, COMMAND-7 The exit code is 1 if ctest fails.
    """
    procedures, exit_code, _ = RESULT_CASES[name]
    project = create_cmake_project(tmp_path / "project", procedures)
    result = run_fortest(project, "test", **temporary)

    # ctest shows the output of the main program only after a failure.
    assert result.exit_code == exit_code
    assert ("100% tests passed" in result.output) == (exit_code == 0)
    assert (RESULTS in result.output) == (exit_code == 1)
    assert re.search(r"CMake .*project", result.output)
    check_nothing_remains(tmp_path)


@pytest.mark.parametrize("build_system", ["fpm", "cmake"])
def test_no_tests(tmp_path: Path, build_system: str) -> None:
    """
    COMMAND-1, DISCOVER-9 A directory without tests is an error, and nothing is built.
    """
    create = {"fpm": create_fpm_project, "cmake": create_cmake_project}[build_system]
    project: Path = create(tmp_path / "project")
    write_tests(project / "test", "subroutine helper()\nend subroutine\n")
    result = run_fortest(project)
    assert result.exit_code == 2
    assert "no tests" in result.output
    assert RESULTS not in result.output


def test_real_library_with_cmake(tmp_path: Path) -> None:
    """
    COMPAT-1 A project can include the directory of the library, as with SOURCE_SUBDIR.
    """
    write_tests(tmp_path / "test", PASSING)
    (tmp_path / "CMakeLists.txt").write_text(
        "cmake_minimum_required(VERSION 3.15)\nproject(sample LANGUAGES Fortran)\nenable_testing()\n"
        f'add_subdirectory("{LIBRARY_DIRECTORY.as_posix()}" library)\n'
        "add_executable(fortest_main test/test_sample.f90 test/fortest_main.f90)\n"
        f"target_link_libraries(fortest_main PRIVATE fortest::assertions)\n{ADD_TEST}\n"
    )
    run_tool(tmp_path, *get_command("generate", "test"))
    configure(tmp_path)
    assert run_fortest(tmp_path).exit_code == 0


# The build.


def test_failed_build_with_fpm(tmp_path: Path) -> None:
    """
    COMMAND-3, COMMAND-8 A program of a previous build is not run, and its report is deleted.
    """
    # fpm ignores modules that are not used.
    procedures: str = PASSING.replace("test_passing()", "test_passing()\n        use sample")
    project = create_fpm_project(tmp_path / "project", procedures)
    assert run_fortest(project, "--report", "report.tsv").exit_code == 0
    assert (project / "report.tsv").exists()

    # The tests are still the same, so only the failed build can be noticed.
    (project / "src" / "sample.f90").write_text("module sample\nthis is an error\nend module\n")
    result = run_fortest(project, "--report", "report.tsv")
    assert result.exit_code == 2
    assert "this is an error" in result.output
    assert RESULTS not in result.output
    assert not (project / "report.tsv").exists()


def test_failed_build_with_cmake(tmp_path: Path) -> None:
    """
    COMMAND-3 A program of a previous build is not run.
    """
    project = create_cmake_project(tmp_path / "project")
    assert run_fortest(project).exit_code == 0
    write_tests(project / "test", PASSING + "    this is an error")
    source = (project / "test" / "test_sample.f90").read_text()
    (project / "test" / "test_sample.f90").write_text(source.replace("implicit none", "implicit none\nsyntax error"))
    result = run_fortest(project)
    assert result.exit_code == 2
    assert "tests passed" not in result.output


def test_missing_main_program_with_fpm(tmp_path: Path) -> None:
    """
    COMMAND-3 fpm succeeds without the main program, for example because auto-tests is off.
    """
    project = create_fpm_project(tmp_path / "project")
    (project / "fpm.toml").write_text(FPM_MANIFEST + "\n[build]\nauto-tests = false\n")
    result = run_fortest(project)
    assert result.exit_code == 2
    assert "[[test]]" in result.output


@pytest.mark.parametrize(("output", "expected"), [
    (b"text\nfortest-executable: a b/main\n", "a b/main"),
    (b"text\r\nfortest-executable: a b/main \r\n", "a b/main"),
    (b'fortest-executable: "a b/main"', "a b/main"),
    (b"", None),
    (b"fortest-executable:\n", None),
    (b"text fortest-executable: a b/main\n", None),
    (b"fortest-executable: missing\n", None),
    (b"fortest-executable: a b\n", None),
    (b"fortest-executable: a b/main\nfortest-executable: a b/main\n", None),
])
def test_line_with_the_executable(tmp_path: Path, output: bytes, expected: str | None) -> None:
    """
    COMMAND-2 Exactly one line must name an existing file.
    """
    (tmp_path / "a b").mkdir()
    (tmp_path / "a b" / "main").write_text("")
    if expected is None:
        with pytest.raises(BuildError):
            find_executable(output, tmp_path)
    else:
        assert find_executable(output, tmp_path) == tmp_path / expected


@pytest.mark.parametrize("tool", ["fpm", "cmake", "ctest"])
def test_missing_tool(tmp_path: Path, tool: str) -> None:
    """
    COMMAND-3 A build system that is not installed is explained.
    """
    create = create_fpm_project if tool == "fpm" else create_cmake_project
    project = create(tmp_path / "project")

    # Provide only the other tool.
    (tmp_path / "bin").mkdir()
    if tool == "ctest":
        if os.name == "nt":
            pytest.skip("symbolic links need a permission")
        for name in ["cmake", "make", "sh", "gmake"]:
            if path := shutil.which(name):
                (tmp_path / "bin" / name).symlink_to(path)
    result = run_fortest(project, PATH=str(tmp_path / "bin"))
    assert result.exit_code == 2
    assert f"{tool} is not found" in result.output
    assert "Traceback" not in result.output


def test_missing_compiler(tmp_path: Path) -> None:
    """
    COMMAND-3, COMMAND-5 --compiler is passed to fpm.
    """
    project = create_fpm_project(tmp_path / "project")
    result = run_fortest(project, "--compiler", "missing-gfortran")
    assert result.exit_code == 2
    assert RESULTS not in result.output


def test_compiler_and_flag(tmp_path: Path) -> None:
    """
    COMMAND-5, COMMAND-9 The options of the build are passed, also with a leading hyphen.
    """
    project = create_fpm_project(tmp_path / "project")
    for flags in [["--flag", "-O1"], ["--flag=-O1 -g"]]:
        result = run_fortest(project, "-v", "--compiler", COMPILER, *flags)
        assert result.exit_code == 0
        assert re.search(rf"^\$ .*fpm.* test fortest_main .*--compiler {COMPILER} .*-O1", result.output, re.M)
        assert re.search(r"^\$ .*fortest_main.* --work-directory ", result.output, re.M)

    # A flag that the compiler does not know shows that the value arrives.
    result = run_fortest(project, "--flag", "-no-such-flag-xyz -Werror")
    if COMPILER == "gfortran":
        assert result.exit_code == 2
        assert "no-such-flag-xyz" in result.output


# The search for the project.


def test_no_build_system(tmp_path: Path) -> None:
    """
    COMMAND-4 Without a build system, the command refers to fortest generate, and writes nothing.
    """
    write_tests(tmp_path / "test", PASSING)
    result = run_fortest(tmp_path)
    assert result.exit_code == 2
    assert "fortest generate" in result.output
    assert not (tmp_path / "test" / "fortest_main.f90").exists()


def test_both_build_systems(tmp_path: Path) -> None:
    """
    COMMAND-2 fpm is used if both files exist, and this is shown.
    """
    project = create_fpm_project(tmp_path / "project")
    (project / "CMakeLists.txt").write_text("project(sample)\n")
    result = run_fortest(project)
    assert result.exit_code == 0
    assert "fpm" in result.output.splitlines()[0]


def test_nearest_project(tmp_path: Path) -> None:
    """
    COMMAND-2 A CMake project inside an fpm project is used, also if it has subdirectories.
    """
    (tmp_path / "fpm.toml").write_text(FPM_MANIFEST)
    project = create_cmake_project(tmp_path / UNUSUAL_NAME, PASSING, "add_subdirectory(test)", is_configured=False)
    (project / "test" / "CMakeLists.txt").write_text(f"# project(comment)\n{ADD_TEST}\n")
    run_tool(project, *get_command("generate", "test"))
    configure(project)
    result = run_fortest(tmp_path, project / "test")
    assert result.exit_code == 0
    assert "CMake" in result.output
    assert "100% tests passed" in result.output


def test_other_directory(tmp_path: Path, temporary: dict[str, str]) -> None:
    """
    COMMAND-2, COMMAND-8 The command can be started anywhere, and paths may be unusual.
    """
    project = create_fpm_project(tmp_path / UNUSUAL_NAME, """
    subroutine test_directory()
        logical :: is_found

        inquire (file="fpm.toml", exist=is_found)
        call assert_true(is_found, "the program runs in the directory of the project")
    end subroutine
""")
    start: Path = tmp_path / "start"
    start.mkdir()
    result = run_fortest(start, f"../{UNUSUAL_NAME}/test", "--report", "my report.tsv", **temporary)
    assert result.exit_code == 0
    assert [path.name for path in start.iterdir()] == ["my report.tsv"]
    assert "test_sample.test_directory\tPASS\t" in (start / "my report.tsv").read_text()
    check_nothing_remains(tmp_path)


def test_build_directory(tmp_path: Path) -> None:
    """
    COMMAND-9, DISCOVER-16 --build-dir refers to the current directory.
    """
    project = create_cmake_project(tmp_path / UNUSUAL_NAME, is_configured=False)
    run_tool(project, *get_command("generate", "test"))
    configure(project, "test/other build")
    write_tests(project / "test" / "other build", PASSING)
    result = run_fortest(tmp_path, f"{UNUSUAL_NAME}/test", "--build-dir", f"{UNUSUAL_NAME}/test/other build")
    assert result.exit_code == 0
    assert "100% tests passed" in result.output
    assert "Warning" not in result.output

    # The default directory has not been configured.
    result = run_fortest(tmp_path, f"{UNUSUAL_NAME}/test")
    assert result.exit_code == 2
    assert "cmake -S" in result.output


# Arguments.


@pytest.mark.parametrize(("build_system", "arguments", "text"), [
    # COMMAND-5, COMMAND-8, COMMAND-9 Options of the other build system.
    ("fpm", ["--build-dir", "build"], "--build-dir"),
    ("cmake", ["--compiler", "gfortran"], "configur"),
    ("cmake", ["--flag", "-O2"], "configur"),
    *[("cmake", option, "fortest_main " + option[0]) for option in [
        ["--filter", "a"], ["--list"], ["--report", "r.tsv"], ["--no-isolation"], ["--no-color"],
    ]],
    # COMMAND-9 Files and patterns.
    *[("fpm", arguments, "--filter") for arguments in [
        ["test/test_sample.f90"], ["test/test_*.f90"], ["test_*.f90"], ["test", "src"], ["missing"],
    ]],
    # COMMAND-6 Limits that are not a time.
    *[("fpm", ["--timeout", value], "--timeout") for value in ["0", "-1", "nan", "inf", "x", ""]],
    ("fpm", ["--unknown"], "--unknown"),
    ("fpm", ["--filt", "a"], "--filt"),
    ("fpm", ["--report", ""], "--report"),
    ("fpm", ["-v", "generate"], "./generate"),
])
def test_wrong_arguments(tmp_path: Path, build_system: str, arguments: list[str], text: str) -> None:
    """
    COMMAND-5, COMMAND-8, COMMAND-9 Wrong arguments give exit code 2, and nothing is written.
    """
    # No build system is started, so its file need not be complete.
    write_tests(tmp_path / "test", PASSING)
    write_tests(tmp_path / "generate", PASSING)
    (tmp_path / "r.tsv").write_text("previous\n")
    (tmp_path / {"fpm": "fpm.toml", "cmake": "CMakeLists.txt"}[build_system]).write_text("project(a)\n")
    result = run_fortest(tmp_path, *arguments)
    assert result.exit_code == 2
    assert text in result.output
    assert "Traceback" not in result.output
    assert list(tmp_path.rglob("fortest_main.f90")) == []
    assert (tmp_path / "r.tsv").read_text() == "previous\n"


def create_special_file(path: Path, kind: str) -> None:
    """
    Create something that is not a regular file. Links refer to things next to the path.
    """
    target: Path = path.with_name("target")
    if kind == "directory":
        path.mkdir()
    elif kind == "pipe":
        if not hasattr(os, "mkfifo"):
            pytest.skip("named pipes need a POSIX system")
        os.mkfifo(path)
    else:
        if kind == "link_to_file":
            target.write_text("content\n")
        elif kind == "link_to_directory":
            target.mkdir()
        try:
            path.symlink_to(target, target_is_directory=kind == "link_to_directory")
        except OSError:
            pytest.skip("symbolic links are not available")


@pytest.mark.parametrize("options", [[], ["--list"]], ids=["run", "list"])
@pytest.mark.parametrize("kind", ["directory", "pipe", "link_to_file", "link_to_directory", "broken_link"])
def test_report_that_is_no_regular_file(tmp_path: Path, kind: str, options: list[str]) -> None:
    """
    COMMAND-8 Nothing but a regular file is replaced by the report, and nothing is written.
    """
    # The check precedes the build, so the project need not be complete.
    write_tests(tmp_path / "test", PASSING)
    (tmp_path / "fpm.toml").write_text(FPM_MANIFEST)
    path: Path = tmp_path / "report.tsv"
    create_special_file(path, kind)
    before = path.lstat()
    result = run_fortest(tmp_path, "--report", "report.tsv", *options)
    assert result.exit_code == 2
    assert "report.tsv is not a regular file" in result.output
    assert not (tmp_path / "test" / "fortest_main.f90").exists()

    # The path and the target of the link are unchanged.
    after = path.lstat()
    assert (after.st_mode, after.st_ino) == (before.st_mode, before.st_ino)
    if kind == "link_to_file":
        assert (tmp_path / "target").read_text() == "content\n"


@pytest.mark.parametrize("path", ["file/report.tsv", "missing/report.tsv"])
def test_report_in_a_wrong_directory(tmp_path: Path, path: str) -> None:
    """
    COMMAND-8 A path that cannot exist is explained, and is not a success.
    """
    project = create_fpm_project(tmp_path / "project")
    (project / "file").write_text("content\n")
    result = run_fortest(project, "--report", path)
    assert result.exit_code == 2
    assert "report" in result.output
    assert "Traceback" not in result.output
    assert (project / "file").read_text() == "content\n"


def test_directory_named_generate(tmp_path: Path) -> None:
    """
    COMMAND-9 A directory "generate" is selected only by "./generate".
    """
    write_tests(tmp_path / "generate", PASSING)
    result = run_fortest(tmp_path, "generate")
    assert result.exit_code == 2
    assert "usage: fortest generate" in result.output

    # Without a build system, the message shows which command has been started.
    result = run_fortest(tmp_path, "./generate")
    assert result.exit_code == 2
    assert "no build system" in result.output.lower()


def test_version() -> None:
    """
    COMMAND-9 --version shows the version.
    """
    result = run_fortest(Path.cwd(), "--version")
    assert result == type(result)(0, f"fortest {__version__}\n")


def test_options_of_the_main_program(tmp_path: Path) -> None:
    """
    COMMAND-8 The options are passed to the main program.
    """
    project = create_fpm_project(tmp_path / "project", PASSING + FAILING)

    # Only the passing test is run.
    result = run_fortest(project, "--filter", "test_passing", "--report", "report.tsv")
    assert result.exit_code == 0
    rows: list[str] = (project / "report.tsv").read_text().splitlines()[1:]
    assert [row.split("\t")[:2] for row in rows] == [["test_sample.test_passing", "PASS"]]

    # The names are shown, and nothing is run. An existing report is kept.
    result = run_fortest(project, "--list", "--report", "report.tsv")
    assert result.exit_code == 0
    assert result.output.endswith("test_sample.test_passing\ntest_sample.test_failing\n")
    assert RESULTS not in result.output
    assert (project / "report.tsv").exists()

    # The notice is written only without isolation.
    result = run_fortest(project, "--no-isolation")
    assert result.exit_code == 1
    assert "cannot be detected" in result.output

    # COMMAND-7 The exit code 2 for a filter without tests is not changed.
    assert run_fortest(project, "--filter", "nothing").exit_code == 2

    # The output has colors only without the option.
    for options, is_colored in [([], True), (["--no-color"], False)]:
        completed = subprocess.run(
            get_command(*options), cwd=project, env=create_environment(), capture_output=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
        )
        assert (b"\x1b[" in completed.stdout[completed.stdout.index(b"\ntest_sample.test_passing"):]) == is_colored


@pytest.mark.parametrize(("statement", "exit_code"), [("stop", 2), ("error stop 3", 3)])
def test_end_without_isolation(tmp_path: Path, statement: str, exit_code: int) -> None:
    """
    COMMAND-7 The exit code 0 is not a success if the main program has not reached its end.
    """
    project = create_fpm_project(tmp_path / "project", ERROR_STOP.replace("error stop 3", statement))
    assert run_fortest(project, "--no-isolation").exit_code == exit_code
    assert run_fortest(project, "--no-isolation", "--report", "report.tsv").exit_code == exit_code


# The time limit and interruptions.


@pytest.mark.parametrize("directive", ["", "!@error_stop code=3\n", "!@x_fail known\n"], ids=["body", "stop", "x_fail"])
def test_timeout_with_fpm(tmp_path: Path, temporary: dict[str, str], directive: str) -> None:
    """
    COMMAND-6 An endless test makes the run fail, and nothing remains.
    """
    project = create_fpm_project(tmp_path / "project", PASSING + directive + ENDLESS.strip())
    result = run_fortest(project, "--timeout", "2", "--report", "report.tsv", **temporary)
    assert result.exit_code == 1
    assert "\ntest_sample.test_endless\n" in result.output
    assert "2 seconds" in result.output
    assert "report" in result.output.splitlines()[-1]
    assert RESULTS not in result.output
    assert not (project / "report.tsv").exists()
    check_nothing_remains(tmp_path)


def test_timeout_with_cmake(tmp_path: Path) -> None:
    """
    COMMAND-6 The limit is passed to ctest, which stops the child processes.
    """
    project = create_cmake_project(tmp_path / "project", ENDLESS)
    result = run_fortest(project, "--timeout", "1.5")
    assert result.exit_code == 1
    assert "\ntest_sample.test_endless\n" in result.output
    assert "Timeout" in result.output
    assert stop_processes(tmp_path) == []


def create_waiting_project(directory: Path) -> Path:
    """
    Create a project whose test starts another program that runs for a long time.
    """
    name, arguments = ("ping", "-n 1000 127.0.0.1") if os.name == "nt" else ("sleep", "1000")
    path = Path(shutil.which(name) or "")
    project = create_fpm_project(
        directory, "subroutine test_wait()\ncharacter(len=1000) :: program_path\n"
        'call get_environment_variable("WAITING_PROGRAM", program_path)\n'
        f'call execute_command_line(trim(program_path) // " {arguments}")\nend subroutine\n'
    )
    shutil.copy(path, project / f"waiting{path.suffix}")
    return project


def test_timeout_of_started_programs(tmp_path: Path, temporary: dict[str, str]) -> None:
    """
    COMMAND-6 Programs that a test has started are also stopped, but no others.
    """
    project = create_waiting_project(tmp_path / "project")
    waiting: str = str(next(project.glob("waiting*")))
    other_directory: Path = tmp_path.parent / f"{tmp_path.name}-other"
    other_directory.mkdir()
    other_path: str = shutil.copy(waiting, other_directory)
    with subprocess.Popen(
        [other_path, *(["-n", "1000", "127.0.0.1"] if os.name == "nt" else ["1000"])], stdout=subprocess.DEVNULL
    ) as other:
        try:
            result = run_fortest(project, "--timeout", "3", WAITING_PROGRAM=waiting, **temporary)
            assert result.exit_code == 1
            check_nothing_remains(tmp_path)
            assert other.poll() is None
        finally:
            other.kill()


@pytest.mark.parametrize("name", ["SIGINT", "SIGTERM", "SIGHUP", "CTRL_BREAK_EVENT"])
def test_interruption(tmp_path: Path, temporary: dict[str, str], name: str) -> None:
    """
    COMMAND-6 After Ctrl+C or a request to end, nothing remains.
    """
    if not hasattr(signal, name) or (os.name == "nt") != (name == "CTRL_BREAK_EVENT"):
        pytest.skip("this signal does not exist on this system")
    project = create_waiting_project(tmp_path / "project")
    waiting: str = str(next(project.glob("waiting*")))
    output_path: Path = tmp_path / "output.txt"
    with start_fortest(
        project, output_path, "--report", "report.tsv", WAITING_PROGRAM=waiting, **temporary
    ) as process:
        # Wait until the test runs. Only the command itself receives the signal.
        wait_until(lambda: b"\ntest_sample.test_wait" in output_path.read_bytes(), process)
        time.sleep(0.5)
        process.send_signal(getattr(signal, name))
        process.wait(timeout=30)
    assert process.returncode == 130
    assert b"Traceback" not in output_path.read_bytes()
    assert not (project / "report.tsv").exists()
    check_nothing_remains(tmp_path)


@ONLY_POSIX
def test_interrupted_build(tmp_path: Path) -> None:
    """
    COMMAND-6 A build is also stopped.
    """
    # The compiler is a program that waits. The test file is new, so that it must be compiled.
    project = create_fpm_project(tmp_path / "project", FAILING)
    compiler: Path = project / "gfortran"
    compiler.write_text(f"#!/bin/sh\ntouch '{project}/started'\nsleep 1000\n")
    compiler.chmod(0o755)
    with start_fortest(project, tmp_path / "output.txt", "--compiler", str(compiler)) as process:
        wait_until((project / "started").exists, process)
        process.send_signal(signal.SIGINT)
        process.wait(timeout=30)
    assert process.returncode == 130
    assert stop_processes(tmp_path) == []


def test_output_is_shown_at_once(tmp_path: Path) -> None:
    """
    COMMAND-1 The output of the tests is not kept until the end.
    """
    project = create_waiting_project(tmp_path / "project")
    waiting: str = str(next(project.glob("waiting*")))
    output_path: Path = tmp_path / "output.txt"
    with start_fortest(project, output_path, "--timeout", "5", WAITING_PROGRAM=waiting) as process:
        wait_until(lambda: b"\ntest_sample.test_wait" in output_path.read_bytes(), process)
        start: float = time.monotonic()
        process.wait(timeout=30)

    # The test ran for the whole time after its name was shown.
    assert time.monotonic() - start > 3


def test_simultaneous_runs(tmp_path: Path, temporary: dict[str, str]) -> None:
    """
    RUN-9 Two runs in the same project do not affect each other.
    """
    project = create_fpm_project(tmp_path / "project", PASSING + FAILING)
    assert run_fortest(project, **temporary).exit_code == 1

    def run_filter(name: str) -> int:
        """
        Run one test, and return the exit code.
        """
        return run_fortest(project, "--filter", name, "--report", f"{name}.tsv", **temporary).exit_code

    names: list[str] = ["test_passing", "test_failing"]
    with ThreadPoolExecutor(2) as executor:
        assert list(executor.map(run_filter, names)) == [0, 1]
    for name in names:
        rows: list[str] = (project / f"{name}.tsv").read_text().splitlines()[1:]
        assert [row.split("\t")[0] for row in rows] == [f"test_sample.{name}"]
    check_nothing_remains(tmp_path)


# The checks of what is run.


@pytest.mark.parametrize("registered", ["test/unit", "test"])
def test_other_main_program_with_fpm(tmp_path: Path, registered: str) -> None:
    """
    COMMAND-11 A main program of another directory is not run.
    """
    project = create_fpm_project(tmp_path / "project")
    write_tests(project / "test" / "unit", PASSING, "test_unit")
    for directory in ["test", "test/unit"]:
        run_tool(project, *get_command("generate", directory))
    (project / "fpm.toml").write_text(
        FPM_MANIFEST + f'\n[build]\nauto-tests = false\n\n[[test]]\nname = "fortest_main"\n'
        f'source-dir = "{registered}"\nmain = "fortest_main.f90"\n'
    )
    for directory in ["test", "test/unit"]:
        result = run_fortest(project, directory)
        assert result.exit_code == (0 if directory == registered else 2)
        assert (RESULTS in result.output) == (directory == registered)
        if directory != registered:
            assert "which file is built" in result.output


def test_other_order_with_fpm(tmp_path: Path) -> None:
    """
    COMMAND-11 A main program with the same names in another order is also another one.
    """
    project = create_fpm_project(tmp_path / "project", PASSING + FAILING)
    write_tests(project / "test" / "unit", FAILING + PASSING)
    run_tool(project, *get_command("generate", "test/unit"))
    (project / "fpm.toml").write_text(
        FPM_MANIFEST + '\n[build]\nauto-tests = false\n\n[[test]]\nname = "fortest_main"\n'
        'source-dir = "test/unit"\nmain = "fortest_main.f90"\n'
    )
    result = run_fortest(project)
    assert result.exit_code == 2
    assert "the order" in result.output


def test_commands_with_cmake(tmp_path: Path) -> None:
    """
    COMMAND-2, COMMAND-9 -v shows the commands, and ctest fails if there are no tests.
    """
    result = run_fortest(create_cmake_project(tmp_path / "project"), "-v", "--timeout", "7")
    assert result.exit_code == 0
    commands: list[str] = re.findall(r"^\$ (.*)$", result.output, re.M)
    for command, text in zip(commands, [
        " --build ", " --show-only=json-v1", " --list", " --output-on-failure --no-tests=error --timeout 7",
    ], strict=True):
        assert text in command


@pytest.mark.parametrize(("tests", "text"), [
    ("", "add_test"),
    ('add_test(NAME other COMMAND "${CMAKE_COMMAND}" -E echo text)', "add_test"),
    ('add_test(NAME other COMMAND "${CMAKE_COMMAND}" -E echo fortest_main_other)', "add_test"),
    *[(f"{ADD_TEST}\nset_tests_properties(all_tests PROPERTIES {name} {value})\n"
       'add_test(NAME other COMMAND "${CMAKE_COMMAND}" -E echo text)', name)
      for name, value in [("DISABLED", "TRUE"), ("WILL_FAIL", "TRUE"), ("SKIP_RETURN_CODE", "1"),
                          ("PASS_REGULAR_EXPRESSION", "Results"), ("SKIP_REGULAR_EXPRESSION", "Results")]],
    *[(f"{ADD_TEST[:-1]} {argument})", argument) for argument in ["--list", "--no-isolation"]],
    ("add_test(NAME part COMMAND fortest_main --filter test_passing)", "which file is built"),
    ("add_executable(other test/unit/test_unit.f90 test/unit/fortest_main.f90)\n"
     "set_target_properties(other PROPERTIES OUTPUT_NAME fortest_main RUNTIME_OUTPUT_DIRECTORY other)\n"
     "target_link_libraries(other PRIVATE assertions)\nadd_test(NAME other COMMAND other)", "which file is built"),
], ids=["none", "other", "similar", "disabled", "will_fail", "skip_code", "pass_text", "skip_text", "list",
        "no_isolation", "part", "other_main"])
def test_wrong_registration_with_cmake(tmp_path: Path, tests: str, text: str) -> None:
    """
    COMMAND-10, COMMAND-11 A project whose CTest does not run the tests is an error.
    """
    write_tests(tmp_path / "test" / "unit", PASSING, "test_unit")
    run_tool(tmp_path, *get_command("generate", "test/unit"))
    project = create_cmake_project(tmp_path, FAILING + PASSING, tests)
    result = run_fortest(project)
    assert result.exit_code == 2
    assert text in result.output
    assert "tests passed" not in result.output


def test_other_registration_with_cmake(tmp_path: Path) -> None:
    """
    COMMAND-10 A test that only lists the names does not matter if another one runs the tests.
    """
    project = create_cmake_project(
        tmp_path, PASSING, f"add_test(NAME names COMMAND fortest_main --list)\n{ADD_TEST}"
    )
    assert run_fortest(project).exit_code == 0


def test_settings_of_ctest(tmp_path: Path) -> None:
    """
    COMMAND-11 The check uses the working directory, the variables, and the launcher of the test.
    """
    # The launcher fails outside the directory or without the variable.
    (tmp_path / "work").mkdir()
    (tmp_path / "launcher.py").write_text(
        "import os, pathlib, subprocess, sys\n"
        "assert pathlib.Path.cwd().name == 'work' and os.environ['LAUNCHER_VALUE'] == 'a b'\n"
        "sys.exit(subprocess.run(sys.argv[1:]).returncode)\n"
    )
    launcher: str = f'"{Path(sys.executable).as_posix()}" "{(tmp_path / "launcher.py").as_posix()}"'
    project = create_cmake_project(tmp_path, PASSING, (
        f"add_test(NAME all_tests COMMAND {launcher} $<TARGET_FILE:fortest_main>\n"
        "    WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}/work)\n"
        'set_tests_properties(all_tests PROPERTIES ENVIRONMENT "OTHER=1;LAUNCHER_VALUE=a b")'
    ))
    result = run_fortest(project)
    assert result.exit_code == 0
    assert "100% tests passed" in result.output


@pytest.mark.parametrize("build_system", ["fpm", "cmake"])
def test_warnings_are_repeated(tmp_path: Path, build_system: str) -> None:
    """
    COMMAND-12, GENERATE-10 Warnings are shown before the build and at the end.
    """
    create = {"fpm": create_fpm_project, "cmake": create_cmake_project}[build_system]
    warned: str = "subroutine test_warned(x)\ninteger :: x\nx = 1\nend subroutine\n"
    project: Path = create(tmp_path / "project", PASSING)
    write_tests(project / "test", PASSING + warned)
    result = run_fortest(project)
    assert result.exit_code == 0
    lines: list[int] = [
        number for number, line in enumerate(result.output.splitlines()) if "test_warned is not run" in line
    ]
    end: int = next(
        number for number, line in enumerate(result.output.splitlines()) if RESULTS in line or "tests passed" in line
    )
    assert len(lines) == 2
    assert lines[0] < end < lines[1]

    # A failed build does not hide them.
    write_tests(project / "test", PASSING + warned + "subroutine helper()\nx = undefined()\nend subroutine\n")
    result = run_fortest(project)
    assert result.exit_code == 2
    assert result.output.count("test_warned is not run") == 2

    # With --strict, nothing is built.
    result = run_fortest(project, "--strict")
    assert result.exit_code == 2
    assert result.output.count("test_warned is not run") == 1
    assert "undefined" not in result.output


def test_errors_of_the_generation(tmp_path: Path) -> None:
    """
    GENERATE-5, GENERATE-9 The command stops before the build after an error.
    """
    project = create_fpm_project(tmp_path / "project")
    (project / "test" / "fortest_main.f90").write_text("program by_hand\nend program\n")
    result = run_fortest(project)
    assert result.exit_code == 2
    assert "not generated by fortest" in result.output
    assert "fortest-executable" not in result.output
