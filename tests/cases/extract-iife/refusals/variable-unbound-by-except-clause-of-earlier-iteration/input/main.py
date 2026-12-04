def f():
    e = 5
    for i in range(2):
        y = e if i == 0 else 0  # [e if i == 0 else 0]
        try:
            1 / 0
        except ZeroDivisionError as e:
            pass
    return y


print(f())
assert f() == 0
