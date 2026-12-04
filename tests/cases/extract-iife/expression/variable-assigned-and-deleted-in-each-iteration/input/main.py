def f():
    out = []
    for i in range(3):
        x = i
        out.append(x if i else 0)  # [x if i else 0]
        del x
    return out


print(f())
assert f() == [0, 1, 2]
