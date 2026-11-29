def unused():
    return 1


def outer(flag):
    if flag:
        pass
    return flag


assert outer(True)
