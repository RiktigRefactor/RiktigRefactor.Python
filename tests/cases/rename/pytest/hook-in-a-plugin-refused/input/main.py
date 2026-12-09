import pytest

assert pytest.main(["-q", "-p", "no:cacheprovider", "-p", "markers_plugin", "--strict-markers", "checks.py"]) == 0
