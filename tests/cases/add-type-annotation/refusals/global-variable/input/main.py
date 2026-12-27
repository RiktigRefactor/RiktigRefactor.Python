COUNT = 1


def count():
    global COUNT
    COUNT = 2  # |COUNT


count()
assert COUNT == 2
