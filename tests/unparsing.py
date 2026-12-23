"""`ast.unparse`, which is new in Python 3.9."""

import sys

if sys.version_info >= (3, 9):
    from ast import unparse
else:
    from astunparse import unparse

__all__ = ["unparse"]
