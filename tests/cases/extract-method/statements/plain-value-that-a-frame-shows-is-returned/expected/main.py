import sys


def variables_of_the_caller():
    return dict(sys._getframe(1).f_locals)


def extracted(number):
    word = "one"
    result = word * number
    return word, result

def describe(number):
    word, result = extracted(number)
    return result, variables_of_the_caller()["word"]


assert describe(2) == ("oneone", "one")
