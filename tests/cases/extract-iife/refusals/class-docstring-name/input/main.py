class C:
    'cls'
    y = __doc__  # [__doc__]


print(C.y)
assert C.y == 'cls'
