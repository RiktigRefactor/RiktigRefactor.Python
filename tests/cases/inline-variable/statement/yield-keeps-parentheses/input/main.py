def relay():
    value = yield 2  # |value
    return value


generator = relay()
assert next(generator) == 2
try:
    generator.send("sent")
except StopIteration as stop:
    assert stop.value == "sent"
