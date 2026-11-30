def numbers():
    seen = 0
    try:
        # [
        seen = 1
        yield seen
        # ]
    except KeyError:
        pass
    yield seen


generator = numbers()
next(generator)
assert generator.throw(KeyError) == 1
