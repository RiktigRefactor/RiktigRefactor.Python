import contextlib


def run(text):
    state = "started"
    with contextlib.suppress(ValueError):
        # [
        state = "parsing"
        return int(text)
        # ]
    return state


assert [run("1"), run("x")] == [1, "parsing"]
