callbacks = []


def start():
    status = "pending"
    callbacks.append(lambda: status)
    # [
    status = "started"
    first, second = 1, 2, 3
    # ]
    return status, first, second


try:
    start()
except ValueError:
    pass
assert callbacks[0]() == "started"
