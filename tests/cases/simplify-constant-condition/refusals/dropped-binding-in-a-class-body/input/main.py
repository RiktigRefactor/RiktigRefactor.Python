x = "global"


def make():
    x = "enclosing"

    class Holder:
        if 0:  # |if
            x = "class"
        seen = x

    return Holder.seen


assert make() == "global"
