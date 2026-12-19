def f():
    prev = int
    type A = prev
    holder = [A]
    # [
    prev = str
    found = holder[0].__value__
    # ]
    return found, prev


print(f())
assert f() == (str, str)
