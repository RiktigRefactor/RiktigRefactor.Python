def f(flag):
    if flag:  # |if
        x = 1
        global counter
    else:
        global counter
    counter = 1


f(True)
assert counter == 1
