def f(c):
    x = ValueError
    try:
        del x
        1 / 0
    except (x if c else ZeroDivisionError):  # [x if c else ZeroDivisionError]
        return 'handled'


print(f(False))
assert f(False) == 'handled'
