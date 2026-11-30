log = []


class Section:
    def __init__(self, name):
        self.name = name

    def __enter__(self):
        log.append("enter " + self.name)

    def __exit__(self, *exception):
        log.append(("exit", self.name, exception[0]))


def ship(orders):
    for order in orders:
        with Section("order"):
            if not order:
                continue
            log.append(order)


ship(["", "a"])
assert log == ["enter order", ("exit", "order", None), "enter order", "a", ("exit", "order", None)]
