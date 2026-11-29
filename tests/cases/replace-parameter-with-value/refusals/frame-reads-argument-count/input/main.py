import sys


def tag(text, marker):  # |marker
    assert sys._getframe().f_code.co_argcount == 2
    return marker + text


assert tag("a", "*") == "*a"
