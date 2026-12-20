import pytest

assert pytest.main(["-q", "-p", "no:cacheprovider", "checks.py"]) == 0
