def note(text):
    log.append(text)
    return text


def generate():
    yield note("ran")  # [note("ran")]


log = []
generate()
assert log == []
