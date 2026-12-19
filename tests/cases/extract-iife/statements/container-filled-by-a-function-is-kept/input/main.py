released = []


class Resource:
    def __del__(self):
        released.append("resource")


def keep(box, value):
    box.append(value)


def run():
    # [
    box = []
    keep(box, Resource())
    count = 1
    # ]
    return count, list(released)


assert run() == (1, [])
assert released == ["resource"]
