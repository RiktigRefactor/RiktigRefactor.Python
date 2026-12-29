name = "module"


def local_name():
    name: str
    try:
        return name
    except UnboundLocalError:
        return "none yet"


assert local_name() == "none yet"
