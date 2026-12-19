import os
import tempfile


def extracted(path):
    with open(path) as lines:
        first = lines.readline()
    return lines, first

def first_line(path):
    lines, first = extracted(path)
    return first


path = os.path.join(tempfile.mkdtemp(), "lines.txt")
with open(path, "w") as out:
    out.write("first\nsecond\n")
assert first_line(path) == "first\n"
