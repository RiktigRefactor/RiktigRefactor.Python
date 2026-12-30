TYPE_CHECKING = "with mypy"

from names import *

assert name_of(1) == "int"
assert TYPE_CHECKING == "with mypy"
