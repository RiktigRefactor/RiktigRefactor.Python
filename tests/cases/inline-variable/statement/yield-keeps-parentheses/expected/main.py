def relay():
    return (yield 2)


generator = relay()
assert next(generator) == 2
try:
    generator.send("sent")
except StopIteration as stop:
    assert stop.value == "sent"
