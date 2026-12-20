seen = []


def run():
    x = 1

    class Holder:
        nonlocal x
        try:
            raise ValueError
        except ValueError as x:
            pass

    # [
    seen.append("after the class")
    seen.append(x)
    # ]


try:
    run()
except NameError:
    pass
assert seen == ["after the class"]
