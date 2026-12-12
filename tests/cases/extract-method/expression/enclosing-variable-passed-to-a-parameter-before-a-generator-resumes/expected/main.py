def extracted(report, value):
    return report(value)

def producer():
    value = "old"

    def reader(report):
        return extracted(report, value)

    yield reader
    value = "new"
    yield


def resume_then_return(seen):
    next(steps)
    return seen


steps = producer()
reader = next(steps)
assert reader(resume_then_return) == "old"
