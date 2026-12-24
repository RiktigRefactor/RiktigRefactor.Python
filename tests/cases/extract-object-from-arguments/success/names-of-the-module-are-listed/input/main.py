def quote(price, qty):  # |quote
    return price * qty


assert quote(2, 3) == 6
assert "__name__" in sorted(globals())
assert globals()["__name__"] == "__main__"
assert len(dir()) > 3
