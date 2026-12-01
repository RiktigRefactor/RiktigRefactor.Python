import sys


class Settings:
    if sys.maxsize > 0:  # |if
        bits: int = 64
    else:
        bits: int = 64


assert Settings.bits == 64
