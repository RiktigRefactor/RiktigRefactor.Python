import sys

if sys.maxsize > 0:
    bits = 64
else:
    bits = 32
size: int = bits  # |size

assert size in (32, 64)
