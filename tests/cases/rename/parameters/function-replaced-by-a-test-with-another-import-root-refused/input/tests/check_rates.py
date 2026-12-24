import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "code"))
import rates

rates.rate_for = lambda region: ("replaced", region)
assert rates.total(1) == ("replaced", 1)
