import os
import tempfile


def f():
    def _extracted1():
        kept = tempfile.TemporaryDirectory()
        result = kept.name
        return kept, result
    kept, result = _extracted1()
    return os.path.exists(result) and bool(kept)


print(f())
assert f() == True
