import lib
import pricing
from lib import double

assert double(pricing.RATE) == 4
assert len(lib.asked_for) > 0
