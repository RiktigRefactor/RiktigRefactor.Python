def f(flag):
    if flag:
        x = 1
    else:
        x = 2
    global counter  # |global
    counter = x


f(True)
assert counter == 1
