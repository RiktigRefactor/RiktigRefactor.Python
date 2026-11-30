def producer():
    value = "old"

    def reader(report):
        return (lambda report, value: report(value))(report, value)

    yield reader
    value = "new"
    yield


def resume_then_return(seen):
    next(steps)
    return seen


steps = producer()
reader = next(steps)
assert reader(resume_then_return) == "old"
