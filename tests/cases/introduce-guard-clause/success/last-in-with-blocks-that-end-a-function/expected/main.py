log = []


class Section:
    def __init__(self, name):
        self.name = name

    def __enter__(self):
        log.append("enter " + self.name)

    def __exit__(self, *exception):
        log.append(("exit", self.name, exception[0]))


def ship(order):
    with Section("outer"):
        with Section("inner"):
            if not order:
                return
            log.append(order)


ship("")
ship("a")
unshipped = ["enter outer", "enter inner", ("exit", "inner", None), ("exit", "outer", None)]
assert log == unshipped + unshipped[:2] + ["a"] + unshipped[2:]
