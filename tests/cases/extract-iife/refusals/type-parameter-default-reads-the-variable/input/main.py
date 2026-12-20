def f():
    prev = int
    class A[T = prev]: pass
    holder = [A]
    # [
    prev = str
    found = holder[0].__type_params__[0].__default__
    # ]
    return found, prev


print(f())
assert f() == (str, str)
