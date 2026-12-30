import importlib


class Rounded(Exception):
    def __str__(self):  # |__str__
        return "2"


assert str(Rounded()) == "2" and not hasattr(importlib, "metadata")
try:
    shown = importlib.machinery.SOURCE_SUFFIXES
except AttributeError:
    shown = []
