import sys


def variables_of_the_caller():
    return dict(sys._getframe(1).f_locals)


def describe(number):
    # [
    word = "one"
    result = word * number
    # ]
    return result, variables_of_the_caller()["word"]


assert describe(2) == ("oneone", "one")
