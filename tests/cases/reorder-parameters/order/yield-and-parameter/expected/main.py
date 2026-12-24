def join(b, a):
    return a, b


def call(received, parameter):
    received.append(join(parameter, (yield 1)))
    received.append(join(a=(yield 2), b=(yield 3)))


received = []
generator = call(received, 0)
assert [next(generator), generator.send("a"), generator.send("b")] == [1, 2, 3]
assert next(generator, None) is None
assert received == [("a", 0), ("b", None)]
