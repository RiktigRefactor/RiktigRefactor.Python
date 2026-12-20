def check():
    if 1:  # |if
        return 1
    else:  # never happens
        return 2


assert check() == 1
