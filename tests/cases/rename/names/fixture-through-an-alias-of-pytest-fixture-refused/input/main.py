import pytest

assert pytest.main(["-q", "-p", "no:cacheprovider", "alias_checks.py"]) == 0
