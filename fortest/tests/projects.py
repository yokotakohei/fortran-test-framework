"""
Small projects for the tests of the fortest command.
"""

# The library is compiled only once for each kind of build system in template_root. The
# projects are copies or users of that result, so that a test compiles only its own files.

import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from functools import cache
from pathlib import Path

# Compiler under test. CMake reads the same environment variable.
COMPILER: str = os.environ.get("FC", "gfortran")

# Directory that contains the Python packages of this checkout.
PYTHON_ROOT: Path = Path(__file__).resolve().parents[1]

# Directory of the Fortran library, which also has its CMakeLists.txt.
LIBRARY_DIRECTORY: Path = PYTHON_ROOT.parent / "fortran"

# Its sources in the order of compilation.
LIBRARY_SOURCES: list[Path] = [
    LIBRARY_DIRECTORY / "src" / f"module_fortest_{name}.f90"
    for name in ["comparison", "ansi", "state", "report", "array_assertions", "assertions", "runner"]
]

# Upper limit for one command.
COMMAND_TIMEOUT_SECONDS: int = 120

# A test that passes, and one that fails.
PASSING: str = """
    subroutine test_passing()
        call assert_equal(1, 1, "one")
    end subroutine
"""
FAILING: str = PASSING.replace("test_passing", "test_failing").replace("1, 1", "1, 2")

# A test that never ends.
ENDLESS: str = """
    subroutine test_endless()
        logical, volatile :: is_running

        ! The variable is volatile, so that the loop is not optimized away.
        is_running = .true.
        do while (is_running)
        end do
        call assert_true(is_running, "never reached")
    end subroutine
"""

FPM_MANIFEST: str = """name = "sample"

[dependencies]
fortest-assertions = { path = "library" }
"""

# The library is imported. {library} and {tests} are replaced.
CMAKE_LISTS: str = """cmake_minimum_required(VERSION 3.15)
project(sample LANGUAGES Fortran)
enable_testing()
add_library(assertions STATIC IMPORTED)
set_target_properties(assertions PROPERTIES
    IMPORTED_LOCATION "{library}/libassertions.a"
    INTERFACE_INCLUDE_DIRECTORIES "{library}"
)
add_executable(fortest_main test/test_sample.f90 test/fortest_main.f90)
target_link_libraries(fortest_main PRIVATE assertions)
{tests}
"""
ADD_TEST: str = "add_test(NAME all_tests COMMAND fortest_main)"


# Directory for the compiled libraries. It is set in conftest.py.
template_root: Path = Path()


@dataclass(frozen=True)
class Result:
    """
    Result of a command.

    Attributes
    ----------
    exit_code : int
        Exit code
    output : str
        Standard output and standard error in the order of their arrival, without colors
    """
    exit_code: int
    output: str


def create_environment(**variables: str) -> dict[str, str]:
    """
    Create the environment for the fortest command.

    Parameters
    ----------
    **variables : str
        Additional variables

    Returns
    -------
    dict[str, str]
        Environment in which the packages of this checkout and the compiler under test are used
    """
    # On Windows, simultaneous processes of fpm may use the same temporary file, so each process
    # of pytest has its own directory.
    temporary: dict[str, str] = {name: str(template_root) for name in ["TEMP", "TMP"]} if os.name == "nt" else {}
    return {
        **os.environ, "PYTHONPATH": str(PYTHON_ROOT), "FPM_FC": COMPILER, "FC": COMPILER, **temporary, **variables,
    }


def get_command(*arguments: str | Path) -> list[str]:
    """
    Get the command line that starts the fortest command of this checkout.
    """
    return [sys.executable, "-m", "fortest_cli.main", *map(str, arguments)]


def decode(output: bytes) -> str:
    """
    Convert an output to a string without colors.
    """
    # The compiler, the build system, and the tests may use different encodings.
    text: str = output.decode("utf-8", "backslashreplace").replace("\r\n", "\n")
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def run_fortest(directory: Path, *arguments: str | Path, **variables: str) -> Result:
    """
    Run the fortest command.

    Parameters
    ----------
    directory : Path
        Working directory
    *arguments : str | Path
        Arguments
    **variables : str
        Additional environment variables

    Returns
    -------
    Result
        Exit code and output
    """
    # Merge the outputs, so that messages keep their order. A pipe would never end if the command
    # left a process behind.
    with tempfile.TemporaryFile() as file:
        completed = subprocess.run(
            get_command(*arguments), cwd=directory, env=create_environment(**variables),
            stdout=file, stderr=subprocess.STDOUT, timeout=COMMAND_TIMEOUT_SECONDS,
        )
        file.seek(0)
        result = Result(completed.returncode, decode(file.read()))
    print(result.output[-5000:])
    return result


def run_tool(directory: Path, *command: str | Path) -> None:
    """
    Run a command that must succeed.
    """
    completed = subprocess.run(
        list(map(str, command)), cwd=directory, env=create_environment(),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=COMMAND_TIMEOUT_SECONDS,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"{command} failed:\n{decode(completed.stdout)}")


def write_tests(directory: Path, procedures: str, module: str = "test_sample") -> None:
    """
    Write a test file.

    Parameters
    ----------
    directory : Path
        Directory for the file. It is created if it does not exist
    procedures : str
        Test procedures
    module : str
        Name of the module and of the file
    """
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{module}.f90").write_text(
        f"module {module}\n    use fortest_assertions\n    implicit none\ncontains\n{procedures}\nend module\n",
        encoding="utf-8",
    )


def copy_library(directory: Path) -> None:
    """
    Copy the Fortran library as a package of fpm.

    Parameters
    ----------
    directory : Path
        Directory for the copy, which must not exist
    """
    (directory / "fortran").mkdir(parents=True)
    shutil.copytree(LIBRARY_DIRECTORY / "src", directory / "fortran" / "src")
    shutil.copy(PYTHON_ROOT.parent / "fpm.toml", directory)


@cache
def _create_template(build_system: str) -> Path:
    """
    Compile the library for a build system once for each process of pytest.
    """
    directory: Path = template_root / build_system
    directory.mkdir(exist_ok=True)
    if build_system == "cmake":
        run_tool(directory, COMPILER, "-c", *LIBRARY_SOURCES)
        run_tool(directory, "ar", "rcs", "libassertions.a", *(path.name for path in directory.glob("*.o")))
        return directory

    # fpm finds the compiled library in a copy, because it uses relative paths.
    copy_library(directory / "library")
    (directory / "fpm.toml").write_text(FPM_MANIFEST)
    (directory / "src").mkdir()
    (directory / "src" / "sample.f90").write_text("module sample\nend module\n")
    write_tests(directory / "test", PASSING)
    run_tool(directory, *get_command("generate", "test"))
    run_tool(directory, "fpm", "build", "--tests")
    return directory


def create_fpm_project(directory: Path, procedures: str = PASSING) -> Path:
    """
    Create a project of fpm.

    Parameters
    ----------
    directory : Path
        Directory of the project, which must not exist
    procedures : str
        Test procedures

    Returns
    -------
    Path
        The same directory
    """
    shutil.copytree(_create_template("fpm"), directory)
    (directory / "test" / "fortest_main.f90").unlink()
    write_tests(directory / "test", procedures)
    return directory


def create_cmake_project(
    directory: Path, procedures: str = PASSING, tests: str = ADD_TEST, is_configured: bool = True
) -> Path:
    """
    Create a project of CMake.

    Parameters
    ----------
    directory : Path
        Directory of the project
    procedures : str
        Test procedures
    tests : str
        Commands of CMake that register the tests
    is_configured : bool
        Whether to create the directory "build"

    Returns
    -------
    Path
        The same directory
    """
    write_tests(directory / "test", procedures)
    (directory / "CMakeLists.txt").write_text(
        CMAKE_LISTS.replace("{library}", _create_template("cmake").as_posix()).replace("{tests}", tests),
        encoding="utf-8",
    )
    if is_configured:
        # The file must exist when the project is configured.
        run_tool(directory, *get_command("generate", "test"))
        configure(directory)
    return directory


def use_local_library(directory: Path) -> list[str]:
    """
    Make a project that downloads the library use the one of this checkout.

    Parameters
    ----------
    directory : Path
        Directory of the project. The dependency in its fpm.toml, if any, is replaced

    Returns
    -------
    list[str]
        Arguments for the configuration with CMake
    """
    manifest: Path = directory / "fpm.toml"
    if manifest.exists():
        copy_library(directory / "library")
        text, count = re.subn(r"\{ git = .* \}", '{ path = "library" }', manifest.read_text(encoding="utf-8"))
        assert count == 1
        manifest.write_text(text, encoding="utf-8")
    return [f"-DFETCHCONTENT_SOURCE_DIR_FORTEST-ASSERTIONS={PYTHON_ROOT.parent.as_posix()}"]


def configure(directory: Path, build_directory: str = "build", *arguments: str) -> None:
    """
    Configure a project of CMake.
    """
    generator: list[str] = ["-G", "Ninja"] if os.name == "nt" else []
    run_tool(directory, "cmake", *generator, "-S", ".", "-B", build_directory, *arguments)
