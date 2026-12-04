def f():
    x = 5
    i = 0
    while (x if i == 0 else 0):  # [x if i == 0 else 0]
        del x
        i += 1
    return i


print(f())
assert f() == 1
