def make():
    def add(a):
        return a + offset
    offset = 1
    return add


assert make()(1) == 2
