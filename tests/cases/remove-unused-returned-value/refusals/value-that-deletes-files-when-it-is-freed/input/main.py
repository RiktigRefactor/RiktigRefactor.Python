import os
import tempfile


def make():
    directory = tempfile.TemporaryDirectory()
    path = directory.name
    return directory, path  # |directory


def use():
    directory, path = make()
    return os.path.isdir(path)


assert use()
