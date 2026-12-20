from lib import __dict__ as namespace_of_lib
import lib

assert lib.outer() == "nested"
assert "hel" + "per" not in namespace_of_lib
