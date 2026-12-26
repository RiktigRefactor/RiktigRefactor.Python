def run(text):
    state = "started"
    try:
        # [
        state = "parsing"
        return int(text)
        # ]
    except ValueError:
        return state


assert [run("1"), run("x")] == [1, "parsing"]
