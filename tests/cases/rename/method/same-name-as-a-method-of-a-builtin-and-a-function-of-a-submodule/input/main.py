import os
from os import path


class Order:
    def join(self):  # |join
        return "joined"


comma = ","
assert Order().join() == "joined"
assert comma.join("ab") == str(",").join("ab") == "a,b"
assert os.path.join("a", "b") == path.join("a", "b")
