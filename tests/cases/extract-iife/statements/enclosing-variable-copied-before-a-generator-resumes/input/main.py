def producer():
    value = "old"

    def reader(resume):
        # [
        text = value.upper()
        resume()
        # ]
        return text

    yield reader
    value = "new"
    yield


steps = producer()
reader = next(steps)
assert reader(lambda: next(steps)) == "OLD"
