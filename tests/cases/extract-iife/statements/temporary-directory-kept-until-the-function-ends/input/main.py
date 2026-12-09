import os
import tempfile


def f():
    # [
    kept = tempfile.TemporaryDirectory()
    result = kept.name
    # ]
    return os.path.exists(result)


assert f() == True
