def peek():
    import lib
    try:
        return lib.first
    except AttributeError:
        return "unset"
