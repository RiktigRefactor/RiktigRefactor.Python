log = []


def run(text):
    state = "started"
    try:
        # [
        state = "done"
        return text
        # ]
    finally:
        log.append(state)


assert run("a") == "a"
assert log == ["done"]
