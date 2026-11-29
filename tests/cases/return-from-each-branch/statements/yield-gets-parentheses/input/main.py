def echo(first):
    if first:
        received = yield "first"
    else:
        received = yield from ["second"]
    return received  # |received


generator = echo(True)
assert next(generator) == "first"
try:
    generator.send("reply")
except StopIteration as stop:
    assert stop.value == "reply"
else:
    raise AssertionError("the generator did not return")
assert list(echo(False)) == ["second"]
