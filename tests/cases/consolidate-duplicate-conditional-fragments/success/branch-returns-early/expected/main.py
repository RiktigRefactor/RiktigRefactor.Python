log = []


def handle(value):
    if value > 0:
        if value > 100:
            return "too big"
        log.append(value)
    else:
        pass
    log.append("handled")
    return "ok"


assert handle(500) == "too big"
assert handle(5) == "ok"
assert handle(-1) == "ok"
assert log == [5, "handled", "handled"]
