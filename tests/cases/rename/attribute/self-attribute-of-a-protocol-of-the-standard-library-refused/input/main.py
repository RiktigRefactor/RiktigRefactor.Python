from importlib.resources.abc import Traversable


class Folder:
    def __init__(self, name):
        self.name = name  # |name

    def get_label(self):
        return self.name

    def __truediv__(self, child):
        return self

    iterdir = read_bytes = read_text = is_dir = is_file = joinpath = open = get_label


folder = Folder("cases")
assert folder.get_label() == "cases"
assert isinstance(folder, Traversable)
