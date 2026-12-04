class C:
    y = __firstlineno__  # [__firstlineno__]


print(C.y)
assert C.y == 1
