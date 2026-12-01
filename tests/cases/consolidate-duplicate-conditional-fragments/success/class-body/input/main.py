import sys


class Settings:
    if sys.maxsize > 2**40:  # |if
        bits = 64
        label = "%d-bit" % bits
    else:
        bits = 32
        label = "%d-bit" % bits


assert Settings.label in ("64-bit", "32-bit")
