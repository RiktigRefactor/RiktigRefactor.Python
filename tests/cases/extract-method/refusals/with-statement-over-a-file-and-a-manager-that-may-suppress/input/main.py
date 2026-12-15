import contextlib
import os
import tempfile


def first_number(path):
    # [
    with open(path) as lines, contextlib.suppress(ValueError):
        number = int(lines.readline())
    # ]
    return number


path = os.path.join(tempfile.mkdtemp(), "lines.txt")
with open(path, "w") as out:
    out.write("12\n13\n")
assert first_number(path) == 12
