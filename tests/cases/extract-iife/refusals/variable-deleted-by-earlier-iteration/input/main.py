def f():
    x = 5
    for i in range(2):
        y = x if i == 0 else 0  # [x if i == 0 else 0]
        if i == 0:
            del x
    return y


print(f())
assert f() == 0
