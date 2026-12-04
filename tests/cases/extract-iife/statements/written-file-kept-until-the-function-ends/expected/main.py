import os
import tempfile


def f(path):
    def _extracted1(path):
        kept = open(path, 'w')
        kept.write('abc')
        return kept
    kept = _extracted1(path)
    with open(path) as file:
        return file.read()


with tempfile.TemporaryDirectory() as directory:
    text = f(os.path.join(directory, 'a.txt'))
    print(repr(text))
    assert text == ''
