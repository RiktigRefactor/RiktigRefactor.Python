log = []


class Resource:
    def __del__(self):
        log.append("freed")


def work():
    held = Resource()
    def _extracted1():
        held = None
        total = 1 + 2
        return held, total
    held, total = _extracted1()
    assert log == ["freed"]
    return total


assert work() == 3
