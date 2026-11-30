log = []


class Section:
    def __init__(self, name):
        self.name = name

    def __enter__(self):
        log.append("enter " + self.name)

    def __exit__(self, *exception):
        log.append(("exit", self.name, exception[0]))


def ship(order):
    with Section("order"):
        if order:  # |if
            log.append(order)
    log.append("done")


ship("")
assert log == ["enter order", ("exit", "order", None), "done"]
