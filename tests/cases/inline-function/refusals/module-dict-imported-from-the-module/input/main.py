from lib import __dict__ as namespace_of_lib
import lib

assert lib.first(2) == 4
assert namespace_of_lib["dou" + "ble"](3) == 6
