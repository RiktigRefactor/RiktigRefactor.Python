def f():
    x = 5
    out = []
    for i in range(2):
        # [
        if i == 0:
            y = x
        else:
            y = 0
        # ]
        out.append(y)
        if i == 0:
            del x
    return out


print(f())
assert f() == [5, 0]
