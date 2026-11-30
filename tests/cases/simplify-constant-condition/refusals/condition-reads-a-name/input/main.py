DEBUG = False


def mode():
    if DEBUG == False:  # |if
        return "release"
    return "debug"


assert mode() == "release"
