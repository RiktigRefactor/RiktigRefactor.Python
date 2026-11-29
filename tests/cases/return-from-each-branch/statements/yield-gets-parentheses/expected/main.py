def echo(first):
    if first:
        return (yield "first")
    else:
        return (yield from ["second"])


generator = echo(True)
assert next(generator) == "first"
try:
    generator.send("reply")
except StopIteration as stop:
    assert stop.value == "reply"
else:
    raise AssertionError("the generator did not return")
assert list(echo(False)) == ["second"]
