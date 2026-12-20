import sys


class T:
    OTHER = 0


class Finder:
    asked = []

    @staticmethod
    def find_spec(name, path=None, target=None):  # |find_spec
        Finder.asked.append(name)


sys.meta_path.insert(0, Finder())
try:
    import no_such_module
except ImportError:
    pass
assert "no_such_module" in Finder.asked
