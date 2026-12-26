def note(text):
    log.append(text)
    return len(log)


def report():
    note("first")
    return note("second")  # [note("second")]


log = []
report()
assert log == ["first", "second"]
