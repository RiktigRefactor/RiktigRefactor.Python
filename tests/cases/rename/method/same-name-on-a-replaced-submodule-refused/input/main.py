import os


class Order:
    def join(self):  # |join
        return "joined"


os.path = Order()
assert os.path.join() == "joined"
