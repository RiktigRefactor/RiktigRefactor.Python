log = []


def numbers():
    # [
    try:
        yield 1
    except GeneratorExit:
        log.append("caught")
    # ]
    log.append("after")


generator = numbers()
next(generator)
generator.close()
assert log == ["caught", "after"]
