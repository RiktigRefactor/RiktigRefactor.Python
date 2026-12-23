class Settings:
    mode = "a"
    trace = []
    if mode == "a":  # |if
        trace.append("a")
    if mode == "b":
        trace.append("b")


assert Settings.trace == ["a"]
