from lib import __dict__ as namespace_of_lib
import lib

assert lib.limit() == 10
assert [name for name in namespace_of_lib if name.isupper()] == []
