def extracted():
    return 'ab' * 2

def label():
    return extracted() + 'c'


assert label() == 'ababc'
