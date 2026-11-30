def mode():
    if __debug__:  # |if
        return "checks"
    return "optimized"


assert mode() in ("checks", "optimized")
