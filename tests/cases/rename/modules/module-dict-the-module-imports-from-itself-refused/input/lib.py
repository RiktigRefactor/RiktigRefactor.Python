def helper():  # |helper
    return 1


from lib import __dict__ as own_namespace

found = own_namespace["hel" + "per"]()
