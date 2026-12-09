import os
import tempfile


def f():
    # [
    kept = tempfile.TemporaryDirectory()
    result = kept.name
    # ]
    return os.path.exists(result) and bool(kept)


assert f() == True
