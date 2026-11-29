def join(first, second, *, end):
    separator = ", "
    return first + separator + second + end


assert join("a", "b", end="!") == "a, b!"
assert join("c", "d", end=".") == "c, d."
