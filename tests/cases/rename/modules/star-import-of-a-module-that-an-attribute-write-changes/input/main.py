import lib
from lib import *

assert helper() == 1
lib.fresh = None
assert lib.helper() == 1
