def check():
    if b"a" == "a":  # |if
        return "equal"
    return "different"


assert check() == "different"
