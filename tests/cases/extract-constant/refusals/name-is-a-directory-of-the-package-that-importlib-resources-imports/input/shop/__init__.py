from importlib import resources


def render(name):
    folder = resources.files(__name__ + "." + "tem" + "plates")
    return folder.joinpath(name).read_text().strip() + "!"  # ["!"]
