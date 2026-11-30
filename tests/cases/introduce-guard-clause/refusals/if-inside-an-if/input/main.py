log = []


def run(a, b):
    for x in a:
        if x:
            if b:  # |if
                log.append(x)
        log.append("end")


run([1], True)
assert log == [1, "end"]
