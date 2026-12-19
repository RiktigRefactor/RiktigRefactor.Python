log = []


class Resource:
    def __del__(self):
        log.append("freed")


def work():
    held = Resource()
    # [
    held = None
    total = 1 + 2
    # ]
    assert log == ["freed"]
    return total


assert work() == 3
