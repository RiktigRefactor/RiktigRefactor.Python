from importlib import resources

TEMPLATE_DIRECTORY = "tem" + "plates"


def render(name):
    folder = resources.files(__name__ + "." + TEMPLATE_DIRECTORY)
    return folder.joinpath(name).read_text().strip().upper()  # [folder.joinpath(name).read_text().strip()]
