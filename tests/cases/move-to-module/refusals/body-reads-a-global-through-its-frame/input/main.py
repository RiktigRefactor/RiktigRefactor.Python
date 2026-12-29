import sys

import pricing


def rate():  # |rate
    return sys._getframe().f_globals["RATE"]


RATE = 3
assert rate() == 3
