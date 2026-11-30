log = []


def ship(order):
    try:
        if order:  # |if
            log.append(order)
    except ValueError:
        pass
    else:
        log.append("shipped")


ship("")
assert log == ["shipped"]
