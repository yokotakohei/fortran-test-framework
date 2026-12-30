"""
Settings of pytest for all tests.
"""

import projects
import pytest


@pytest.fixture(scope="session", autouse=True)
def template_root(tmp_path_factory: pytest.TempPathFactory) -> None:
    """
    Choose the directory in which projects.py compiles the library.
    """
    projects.template_root = tmp_path_factory.mktemp("templates")
