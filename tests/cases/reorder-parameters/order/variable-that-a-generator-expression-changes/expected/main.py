def join(b, a):
    return a, b


def call():
    changing = 1
    later = (changing := number for number in [2])
    return join(a=changing, b=list(later))


assert call() == (1, [2])
