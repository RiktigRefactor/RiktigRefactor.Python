def join(first, second, *, separator, end):
    return first + separator + second + end


assert join("a", "b", end="!", separator=", ") == "a, b!"  # |separator
assert join("c", "d", separator=", ", end=".") == "c, d."
