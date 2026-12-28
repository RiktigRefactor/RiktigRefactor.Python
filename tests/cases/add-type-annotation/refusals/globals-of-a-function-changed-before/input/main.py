from typing import Optional


def forget(name):
    del forget.__globals__[name]


forget("Opt" + "ional")


def size(text):  # |text
    return len(text)


assert size("abc") == 3
