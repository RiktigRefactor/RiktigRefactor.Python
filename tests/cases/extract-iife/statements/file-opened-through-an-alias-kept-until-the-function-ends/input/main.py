import os
import tempfile

open_file = open


def f(path):
    # [
    kept = open_file(path, "w")
    kept.write("abc")
    # ]
    return os.path.getsize(path)


with tempfile.TemporaryDirectory() as directory:
    assert f(os.path.join(directory, "a.txt")) == 0
