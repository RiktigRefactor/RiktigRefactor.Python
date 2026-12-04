import os
import tempfile


def f(path):
    # [
    kept = open(path, 'w')
    kept.write('abc')
    # ]
    with open(path) as file:
        return file.read()


with tempfile.TemporaryDirectory() as directory:
    text = f(os.path.join(directory, 'a.txt'))
    print(repr(text))
    assert text == ''
