def sign(n, out):
    if n < 0:
      out.append("-")
      out.append(n)
    else:
            out.append("+")
            out.append(n)


out = []
sign(-1, out)
sign(2, out)
assert out == ["-", -1, "+", 2]
