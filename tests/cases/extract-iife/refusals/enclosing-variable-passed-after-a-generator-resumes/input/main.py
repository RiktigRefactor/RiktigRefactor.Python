def producer():
    value = "old"

    def reader(report, resume):
        return report(resume(), value)  # [report(resume(), value)]

    yield reader
    value = "new"
    yield


steps = producer()
reader = next(steps)
assert reader(lambda _, seen: seen, lambda: next(steps)) == "new"
