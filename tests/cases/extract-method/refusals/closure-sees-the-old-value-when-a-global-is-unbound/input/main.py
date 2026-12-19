callbacks = []


def start():
    status = "pending"
    callbacks.append(lambda: status)
    # [
    status = "started"
    handler = HANDLER
    # ]
    return status, handler


try:
    start()
except NameError:
    pass
assert callbacks[0]() == "started"
