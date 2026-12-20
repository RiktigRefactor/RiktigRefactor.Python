from importlib import resources


def shout(text):  # |shout
    return text.strip().upper()


def render(name):
    folder = resources.files(__name__ + "." + "tem" + "plates")
    return shout(folder.joinpath(name).read_text())
