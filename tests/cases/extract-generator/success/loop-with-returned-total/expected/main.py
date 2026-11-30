def report(rows):
    yield "start"
    total = 0
    def _extracted1(rows, total):
        for row in rows:
            total += row
            sent = yield row
            if sent:
                total += sent
        return total
    total = yield from _extracted1(rows, total)
    yield total


generator = report([1, 2])
assert next(generator) == "start"
assert next(generator) == 1
assert generator.send(10) == 2
assert next(generator) == 13
