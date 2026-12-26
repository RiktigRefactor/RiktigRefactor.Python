import sys


class OrderError(Exception):
    def total(self):  # |total
        return 1

    def label(self):
        return self.total()


try:
    raise OrderError()
except OrderError:
    caught = sys.exc_info()[0]


class Special(caught):
    def total(self):
        return 2


assert Special().label() == 2
