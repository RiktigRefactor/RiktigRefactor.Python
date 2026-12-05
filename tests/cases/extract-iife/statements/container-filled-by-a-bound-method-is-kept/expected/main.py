released = []


class Resource:
    def __del__(self):
        released.append("resource")


def run():
    def _extracted1():
        box = []
        put = box.append
        put(Resource())
        count = 1
        return box, put, count
    box, put, count = _extracted1()
    return count, list(released)


assert run() == (1, [])
assert released == ["resource"]
