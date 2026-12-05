import os
import tempfile
import tokenize

buffers = []


def f(path):
    def _extracted1(path):
        kept = tokenize.open(path)
        buffers.append(kept.buffer)
        return kept
    kept = _extracted1(path)
    return buffers[0].closed


with tempfile.TemporaryDirectory() as directory:
    path = os.path.join(directory, 'a.py')
    with open(path, 'w') as file:
        file.write('x = 1\n')
    closed = f(path)
    buffers.clear()
    assert closed is False
