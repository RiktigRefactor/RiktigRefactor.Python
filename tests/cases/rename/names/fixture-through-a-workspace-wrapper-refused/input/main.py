import pytest

assert pytest.main(["-q", "-p", "no:cacheprovider", "wrapper_checks.py"]) == 0
