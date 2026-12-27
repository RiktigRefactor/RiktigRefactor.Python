import os
import sys
from pathlib import Path

import pytest

from riktigrefactor import batch_switch, python_version

if sys.version_info < (3, 6):

    @pytest.fixture
    def tmp_path(tmp_path):
        """The pytest for Python 3.5 gives a path of the package pathlib2."""
        return Path(str(tmp_path))


@pytest.fixture(autouse=True)
def projects_are_for_the_running_python(request, monkeypatch):
    """Most tests are not about the version of Python, so their projects do not name one."""
    if request.node.get_closest_marker("projects_name_their_python") is None:
        running = python_version.ChosenVersion(
            python_version.RUNNING_VERSION, "the tests"
        )
        monkeypatch.setattr(
            python_version, "_version_that_the_project_names", lambda root: running
        )


@pytest.fixture
def batch_switched_on(monkeypatch):
    """For tests of what users would reach if batch mode were on."""
    monkeypatch.setattr(batch_switch, "BATCH_IS_ON", True)


@pytest.hookimpl(optionalhook=True)
def pytest_xdist_auto_num_workers():
    """Writing expected results is serial: tests that rewrite one file would lose each other's changes."""
    if os.environ.get("RIKTIG_WRITE_EXPECTED"):
        return 0
    return (
        os.cpu_count()
    )  # xdist counts physical cores, but most tests wait for a program
