def outer(flag):
    if flag:
        def unused():  # |unused
            return 1
    return flag


assert outer(True)
