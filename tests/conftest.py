import os
import sys
from pathlib import Path

import pytest

from riktigrefactor import batch_switch

if sys.version_info < (3, 6):

    @pytest.fixture
    def tmp_path(tmp_path):
        """The pytest for Python 3.5 gives a path of the package pathlib2."""
        return Path(str(tmp_path))


@pytest.fixture
def batch_switched_on(monkeypatch):
    """For tests of what users would reach if batch mode were on."""
    monkeypatch.setattr(batch_switch, "BATCH_IS_ON", True)


@pytest.hookimpl(optionalhook=True)
def pytest_xdist_auto_num_workers():
    """Writing expected results is serial: tests that rewrite one file would lose each other's changes."""
    if os.environ.get("RIKTIG_WRITE_EXPECTED"):
        return 0
    return None
