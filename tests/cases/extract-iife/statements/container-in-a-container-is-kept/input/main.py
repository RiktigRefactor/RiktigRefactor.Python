released = []


class Resource:
    def __del__(self):
        released.append("resource")


def run():
    # [
    boxes = [[]]
    boxes[0].append(Resource())
    count = 1
    # ]
    return count, list(released)


assert run() == (1, [])
assert released == ["resource"]
