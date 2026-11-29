def helper():
    return "module"


def outer():
    def helper():  # |helper
        return "nested"

    return helper()


assert outer() == "nested"
assert helper() == "module"
