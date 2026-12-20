import os
import tempfile


def write(path):
    out = open(path, "w")
    out.write("data")
    # [
    out = None
    done = True
    # ]
    return done


path = os.path.join(tempfile.mkdtemp(), "f.txt")
assert write(path)
with open(path) as f:
    assert f.read() == "data"
