def check(a, b):
    if a:  # |if
      if b:
              for n in (1, 2):
                a += n
              a *= 2
    return a


assert check(1, 1) == 8
assert check(1, 0) == 1
