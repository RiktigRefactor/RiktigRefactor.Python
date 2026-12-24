import warnings

warnings.simplefilter("ignore")


def numbers(log):
    # [
    for turn in range(2):
        try:
            int("x")
        except ValueError:
            yield turn
        finally:
            if turn == 1:
                continue
    # ]
    log.append("after")


log = []
found = numbers(log)
assert [next(found), next(found)] == [0, 1]
found.close()
assert log == ["after"]
