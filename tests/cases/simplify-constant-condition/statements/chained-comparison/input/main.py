def check():
    if -1 < 0 <= -0 == False:  # |if
        return "chained"
    return "not chained"


assert check() == "chained"
