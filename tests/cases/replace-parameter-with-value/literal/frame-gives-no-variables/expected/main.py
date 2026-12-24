import sys


def tag(text):
    marker = "*"
    assert sys._getframe().f_code.co_name.isidentifier()
    return marker + text


assert tag("a") == "*a"
