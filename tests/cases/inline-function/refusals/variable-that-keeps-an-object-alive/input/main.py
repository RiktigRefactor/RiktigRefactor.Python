import os
import tempfile


def exists(path):
    holder = os.path.isdir(path)
    return holder and os.path.isdir(path)


def check():
    holder = tempfile.TemporaryDirectory()
    path = holder.name
    return exists(path)  # |exists


assert check()
