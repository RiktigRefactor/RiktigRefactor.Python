released = []


class Resource:
    def __del__(self):
        released.append("resource")


def fill(box):
    box.append(Resource())


def run():
    def _extracted1():
        boxes = [[]]
        list(map(fill, boxes))
        count = 1
        return boxes, count
    boxes, count = _extracted1()
    return count, list(released)


assert run() == (1, [])
assert released == ["resource"]
