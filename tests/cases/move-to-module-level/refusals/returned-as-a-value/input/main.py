def outer():
    def one():  # |one
        return 1

    return one


assert outer() is not outer()
