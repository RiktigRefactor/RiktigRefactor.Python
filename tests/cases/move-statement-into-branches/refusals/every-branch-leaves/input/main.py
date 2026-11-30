def check(n):
    if n < 0:
        raise ValueError(n)
    else:
        return n
    print("never")  # |print


assert check(1) == 1
