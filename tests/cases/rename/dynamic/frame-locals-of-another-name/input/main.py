import sys


def name_of_the_test():
    variables = sys._getframe(1).f_locals
    return variables["self"].name if "self" in variables else ""


class Test:
    name = "total"

    def run(self):
        found = name_of_the_test()  # |found
        return found


assert Test().run() == "total"
