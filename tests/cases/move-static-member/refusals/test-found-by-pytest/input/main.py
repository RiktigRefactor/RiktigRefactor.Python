import pytest

import order_checks

assert pytest.main(["-q", "-p", "no:cacheprovider", "order_checks.py"]) == 0
assert order_checks.ran == ["total"]
