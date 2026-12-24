counter = 0


def f(flag):
    if flag:
        pass
    else:
        global counter
    print(counter)  # |print


f(True)
