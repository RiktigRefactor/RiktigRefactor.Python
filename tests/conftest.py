import os
import sys
from pathlib import Path

import pytest

if sys.version_info < (3, 6):

    @pytest.fixture
    def tmp_path(tmp_path):
        """The pytest for Python 3.5 gives a path of the package pathlib2."""
        return Path(str(tmp_path))


@pytest.hookimpl(optionalhook=True)
def pytest_xdist_auto_num_workers():
    """Writing expected results is serial: tests that rewrite one file would lose each other's changes."""
    if os.environ.get("RIKTIG_WRITE_EXPECTED"):
        return 0
    return None
