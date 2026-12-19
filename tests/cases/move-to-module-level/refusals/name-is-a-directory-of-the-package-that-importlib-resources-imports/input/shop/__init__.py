from importlib import resources


def render(name):
    def templates(text):  # |templates
        return text.strip().upper()

    folder = resources.files(__name__ + "." + "tem" + "plates")
    return templates(folder.joinpath(name).read_text())
