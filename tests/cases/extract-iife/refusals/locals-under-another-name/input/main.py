names_here = locals


def names(a):
    return sorted(names_here())  # [sorted(names_here())]


print(names(1))
assert names(1) == ["a"]
