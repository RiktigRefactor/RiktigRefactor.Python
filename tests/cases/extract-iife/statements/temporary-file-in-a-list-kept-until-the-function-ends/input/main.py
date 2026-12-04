import os
from tempfile import NamedTemporaryFile


def f():
    # [
    kept = [NamedTemporaryFile()]
    result = kept[0].name
    # ]
    return os.path.exists(result)


print(f())
assert f() == True
