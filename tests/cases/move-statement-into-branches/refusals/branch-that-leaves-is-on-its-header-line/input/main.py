def f(kind):
    if kind == "none": return None
    elif kind == "one":
        x = 1
    else:
        x = 2
    x += 1  # |x
    return x


assert [f("none"), f("one"), f("two")] == [None, 2, 3]
