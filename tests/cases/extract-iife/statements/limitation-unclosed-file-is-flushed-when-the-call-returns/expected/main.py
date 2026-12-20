import os
import tempfile


def write(path):
    out = open(path, "w")
    out.write("data")
    def _extracted1():
        out = None
        done = True
        return out, done
    out, done = _extracted1()
    return done


path = os.path.join(tempfile.mkdtemp(), "f.txt")
assert write(path)
with open(path) as f:
    assert f.read() == "data"
