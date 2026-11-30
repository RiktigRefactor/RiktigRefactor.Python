def f(text):
    number = -1
    try:
        number = int(text)  # |number
        return number
    except ValueError:
        return number


assert f("4") == 4
assert f("x") == -1
