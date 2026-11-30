def sign(n, out):
    if n < 0:
      out.append("-")
    else:
            out.append("+")
    out.append(n)  # |out


out = []
sign(-1, out)
sign(2, out)
assert out == ["-", -1, "+", 2]
