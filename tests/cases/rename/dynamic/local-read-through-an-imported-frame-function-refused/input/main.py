from inspect import getargvalues
from inspect import stack as frames_of_the_stack


def peek():
    return getargvalues(frames_of_the_stack()[1][0]).locals["secret"]


def f():
    secret = 41  # |secret
    return peek() + secret


assert f() == 82
