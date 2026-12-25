import sys

sys.path.insert(0, "lib")
from json import Order as Kind

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
