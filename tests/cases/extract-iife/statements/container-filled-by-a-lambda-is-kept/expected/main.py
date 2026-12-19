released = []


class Resource:
    def __del__(self):
        released.append("resource")


def run():
    def _extracted1():
        box = []
        (lambda target: target.append(Resource()))(box)
        count = 1
        return box, count
    box, count = _extracted1()
    return count, list(released)


assert run() == (1, [])
assert released == ["resource"]
