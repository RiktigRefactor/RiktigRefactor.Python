def f(x):  # |x
    return f"{x \
=}"


assert f(3) == "x \\\n=3"
