def check():
    if "a" in "abc":  # |if
        return "found"
    return "missing"


assert check() == "found"
