import os
import tempfile

open_file = open


def f(path):
    def _extracted1(path):
        kept = open_file(path, "w")
        kept.write("abc")
        return kept
    kept = _extracted1(path)
    return os.path.getsize(path)


with tempfile.TemporaryDirectory() as directory:
    assert f(os.path.join(directory, "a.txt")) == 0
