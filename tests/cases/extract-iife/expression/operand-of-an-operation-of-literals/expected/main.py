def label():
    return (lambda: 'ab' * 2)() + 'c'


assert label() == 'ababc'
