def check():
    if (1, 2) == (1, 2):  # |if
        return "same"
    return "different"


assert check() == "same"
