def join(a, b):  # |join
    return a, b


def call():
    changing = 1
    later = (changing := number for number in [2])
    return join(changing, list(later))


assert call() == (1, [2])
