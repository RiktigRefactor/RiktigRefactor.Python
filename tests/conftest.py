import sys
from pathlib import Path

import pytest

if sys.version_info < (3, 6):

    @pytest.fixture
    def tmp_path(tmp_path):
        """The pytest for Python 3.5 gives a path of the package pathlib2."""
        return Path(str(tmp_path))
