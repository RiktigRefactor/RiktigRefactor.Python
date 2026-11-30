def run():
    label = "a"

    def labels():
        # [
        yield label
        yield label
        # ]

    generator = labels()
    first = next(generator)
    label = "b"
    return [first, next(generator)]


assert run() == ["a", "b"]
