class Resource:
    def __del__(self):
        pass


def work():
    held = Resource()
    # [
    held = None
    total = 1 + 2
    # ]
    return total


assert work() == 3
