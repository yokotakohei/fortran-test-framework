"""
Tests of the Python package and of the version numbers. They need setuptools, but no compiler.
"""

import re
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

from projects import PYTHON_ROOT

from fortest import __version__

# Root of this checkout.
ROOT: Path = PYTHON_ROOT.parent


def test_versions() -> None:
    """
    All files that contain the version have the same one.
    """
    cmake: str = (ROOT / "fortran" / "CMakeLists.txt").read_text(encoding="utf-8")
    versions: dict[str, str] = {
        "fpm.toml": tomllib.loads((ROOT / "fpm.toml").read_text(encoding="utf-8"))["version"],
        "CMakeLists.txt": re.search(r"^project\(.* VERSION (\S+) ", cmake, re.M)[1],
        "pyproject.toml": tomllib.loads((PYTHON_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"],
        "__init__.py": __version__,
    }
    assert len(set(versions.values())) == 1, versions


def test_content_of_the_wheel(tmp_path: Path) -> None:
    """
    The package that pip installs contains the two Python packages, and not the tests.
    """
    # Build a copy, because setuptools writes into the directory of the sources.
    source: Path = tmp_path / "source"
    shutil.copytree(PYTHON_ROOT, source, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", "build", "dist"))
    completed = subprocess.run(
        [sys.executable, "-c", f"from setuptools import build_meta; build_meta.build_wheel({str(tmp_path)!r})"],
        cwd=source, capture_output=True, encoding="utf-8", errors="backslashreplace", timeout=120,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr

    # Everything except for the description of the package is one of the source files.
    with zipfile.ZipFile(next(tmp_path.glob("fortest-*.whl"))) as wheel:
        names: set[str] = {name for name in wheel.namelist() if ".dist-info/" not in name}
    required: set[str] = {
        path.relative_to(PYTHON_ROOT).as_posix()
        for package in ["fortest", "fortest_cli"] for path in (PYTHON_ROOT / package).glob("*.py")
    }
    assert "fortest_cli/main.py" in required
    assert names == required
