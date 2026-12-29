name = "module"


def local_name():
    name: object  # |name
    try:
        return name
    except UnboundLocalError:
        return "none yet"


assert local_name() == "none yet"
