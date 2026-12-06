class Resource:
    def __del__(self):
        pass


def work():
    held = Resource()
    def _extracted1():
        held = None
        total = 1 + 2
        return held, total
    held, total = _extracted1()
    return total


assert work() == 3
