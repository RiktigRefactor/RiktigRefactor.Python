log = []


def handle(value):
    if value > 0:  # |if
        if value > 100:
            return "too big"
        log.append(value)
        log.append("handled")
    else:
        log.append("handled")
    return "ok"


assert handle(500) == "too big"
assert handle(5) == "ok"
assert handle(-1) == "ok"
assert log == [5, "handled", "handled"]
