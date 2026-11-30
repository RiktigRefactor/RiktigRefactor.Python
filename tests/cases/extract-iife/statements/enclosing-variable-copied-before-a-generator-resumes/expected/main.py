def producer():
    value = "old"

    def reader(resume):
        def _extracted1(value, resume):
            text = value.upper()
            resume()
            return text
        text = _extracted1(value, resume)
        return text

    yield reader
    value = "new"
    yield


steps = producer()
reader = next(steps)
assert reader(lambda: next(steps)) == "OLD"
