import os
import tempfile


def extracted(lines):
    first = lines.readline()
    second = lines.readline()
    return first, second

def two_lines(path):
    with open(path) as lines:
        first, second = extracted(lines)
    return first, second


path = os.path.join(tempfile.mkdtemp(), "lines.txt")
with open(path, "w") as out:
    out.write("first\nsecond\n")
assert two_lines(path) == ("first\n", "second\n")
