import os
import tempfile


def first_line(path):
    def _extracted1(path):
        with open(path) as lines:
            first = lines.readline()
        return lines, first
    lines, first = _extracted1(path)
    return first


path = os.path.join(tempfile.mkdtemp(), "lines.txt")
with open(path, "w") as out:
    out.write("first\nsecond\n")
assert first_line(path) == "first\n"
