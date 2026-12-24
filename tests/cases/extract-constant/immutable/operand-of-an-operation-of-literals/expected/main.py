SUFFIX = 'c'


def label():
    return 'ab' * 2 + SUFFIX


assert label() == 'ababc'
