def producer():
    value = "old"

    def reader(resume):
        return value.replace("o", resume())  # [value.replace("o", resume())]

    yield reader
    value = "new"
    yield "0"


steps = producer()
reader = next(steps)
assert reader(lambda: next(steps)) == "0ld"
