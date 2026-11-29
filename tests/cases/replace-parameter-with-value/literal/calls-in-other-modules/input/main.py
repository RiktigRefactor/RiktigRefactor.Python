import lib
from lib import scaled

assert scaled(2, 10) == 20
assert lib.scaled(3, factor=10) == 30
