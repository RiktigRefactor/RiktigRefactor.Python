import os
from tempfile import NamedTemporaryFile


def f():
    def _extracted1():
        kept = [NamedTemporaryFile()]
        result = kept[0].name
        return kept, result
    kept, result = _extracted1()
    return os.path.exists(result)


print(f())
assert f() == True
