trace = []


def log(text):
    trace.append(text)
    return text


def both():
    return log("a") + log("b")  # [log("b")]


assert both() == "ab"
assert trace == ["a", "b"]
