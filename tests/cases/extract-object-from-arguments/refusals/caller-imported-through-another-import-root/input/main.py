import sys

sys.path.insert(0, "tests")

from helpers import quote

assert quote(2, 3) == 6
