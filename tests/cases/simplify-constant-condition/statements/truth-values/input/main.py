def check():
    if "" or None or -0 or 0.0 or b"" or (not "text"):  # |if
        return "something is true"
    return "all false"


assert check() == "all false"
