def join(a, b):  # |join
    return a, b


def call(received, parameter):
    received.append(join((yield 1), parameter))
    received.append(join((yield 2), (yield 3)))


received = []
generator = call(received, 0)
assert [next(generator), generator.send("a"), generator.send("b")] == [1, 2, 3]
assert next(generator, None) is None
assert received == [("a", 0), ("b", None)]
