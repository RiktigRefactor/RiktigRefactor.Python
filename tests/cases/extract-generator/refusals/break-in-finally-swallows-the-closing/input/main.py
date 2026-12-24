import warnings

warnings.simplefilter("ignore")


def numbers(log):
    # [
    while True:
        try:
            yield 1
        finally:
            break
    # ]
    log.append("after")


log = []
found = numbers(log)
next(found)
found.close()
assert log == ["after"]
