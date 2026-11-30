log = []


def numbers(count):
    def _extracted1(count):
        for number in range(count):
            try:
                yield number
            except ValueError:
                log.append("value")
            finally:
                log.append("finally")
    yield from _extracted1(count)
    log.append("end")


generator = numbers(3)
assert next(generator) == 0
assert generator.throw(ValueError) == 1
generator.close()
assert log == ["value", "finally", "finally"]
