trace = []


def is_ready(state):
    trace.append("is_ready")
    return state == "ready"


def start(state):
    if is_ready(state) and state:  # [is_ready(state)]
        return "started"
    return "waiting"


assert start("ready") == "started"
assert start("idle") == "waiting"
assert trace == ["is_ready", "is_ready"]
