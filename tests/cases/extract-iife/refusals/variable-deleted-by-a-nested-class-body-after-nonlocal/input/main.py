seen = []


def run():
    x = 1

    class Outer:
        class Inner:
            nonlocal x
            del x

    # [
    seen.append("after the class")
    seen.append(x)
    # ]


try:
    run()
except NameError:
    pass
assert seen == ["after the class"]
