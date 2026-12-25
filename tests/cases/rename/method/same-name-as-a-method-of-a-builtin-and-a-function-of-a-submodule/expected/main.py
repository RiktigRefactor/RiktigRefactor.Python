import os
from os import path


class Order:
    def merge(self):
        return "joined"


comma = ","
assert Order().merge() == "joined"
assert comma.join("ab") == str(",").join("ab") == "a,b"
assert os.path.join("a", "b") == path.join("a", "b")
