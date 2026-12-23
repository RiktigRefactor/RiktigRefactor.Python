"""Reads TOML with the first reader that the running Python can have."""

import sys

if sys.version_info >= (3, 11):
    from tomllib import loads
elif sys.version_info >= (3, 6):
    from tomli import loads
else:
    from toml import loads

__all__ = ["loads"]
