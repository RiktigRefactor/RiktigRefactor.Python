import builtins


def names(a):
    return sorted(builtins.locals())  # [sorted(builtins.locals())]


print(names(1))
assert names(1) == ["a"]
