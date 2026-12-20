def f():
    item = 0
    item = 9  # |item
    for item in range(2):
        pass
    return item


assert f() == 1
