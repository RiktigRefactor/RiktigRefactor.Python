def producer():
    value = "old"

    def reader(resume):
        # [
        resume()
        print(value)
        # ]
        return value

    yield reader
    value = "new"
    yield


steps = producer()
reader = next(steps)
assert reader(lambda: next(steps)) == "new"
