from importlib.resources.abc import Traversable


class Folder:
    def __init__(self, name):
        self.label = name  # |label

    def get_label(self):
        return self.label

    def __truediv__(self, child):
        return self

    iterdir = read_bytes = read_text = is_dir = is_file = joinpath = open = get_label


folder = Folder("cases")
assert folder.get_label() == "cases"
assert not isinstance(folder, Traversable)
