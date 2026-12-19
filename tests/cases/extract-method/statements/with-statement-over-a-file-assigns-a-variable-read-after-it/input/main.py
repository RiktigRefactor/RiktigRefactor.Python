import os
import tempfile


def first_line(path):
    # [
    with open(path) as lines:
        first = lines.readline()
    # ]
    return first


path = os.path.join(tempfile.mkdtemp(), "lines.txt")
with open(path, "w") as out:
    out.write("first\nsecond\n")
assert first_line(path) == "first\n"
