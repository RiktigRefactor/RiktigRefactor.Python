log = []


def run(values):
    for value in values:
        try:
            if value % 2:  # |if
                log.append("odd")
                log.append(value)
            else:
                log.append("even")
                log.append(value)
        finally:
            log.append("finally")


run([1, 2])
assert log == ["odd", 1, "finally", "even", 2, "finally"]
