log = []


def ship(order, paid):
    if paid:  # |if
        # send it
        log.append(order)
        log.append("""two
    lines""")


ship("a", False)
ship("b", True)
assert log == ["b", "two\n    lines"]
