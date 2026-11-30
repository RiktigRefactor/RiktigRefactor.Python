def producer():
    value = "old"

    def reader(resume):
        return value.replace("o", resume()) + value  # [value.replace("o", resume()) + value]

    yield reader
    value = "new"
    yield "0"


steps = producer()
reader = next(steps)
assert reader(lambda: next(steps)) == "0ldnew"
