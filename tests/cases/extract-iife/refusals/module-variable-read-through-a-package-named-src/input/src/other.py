def peek():
    import src.lib as lib
    try:
        return lib.first
    except AttributeError:
        return "unset"
