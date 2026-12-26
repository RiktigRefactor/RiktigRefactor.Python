import os
import tempfile


def make_files():
    directory = tempfile.TemporaryDirectory()
    return directory, directory.name


def endgame():
    lead = "ahead"
    result = "Win"
    return result


def score():
    _, path = make_files()
    result = endgame()
    return result, os.path.exists(path)


assert score()[0] == "Win"
