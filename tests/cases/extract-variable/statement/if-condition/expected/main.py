trace = []


def is_ready(state):
    trace.append("is_ready")
    return state == "ready"


def start(state):
    ready = is_ready(state)
    if ready and state:
        return "started"
    return "waiting"


assert start("ready") == "started"
assert start("idle") == "waiting"
assert trace == ["is_ready", "is_ready"]
