from collections import defaultdict

released = []


class Resource:
    def __del__(self):
        released.append("resource")


def run():
    # [
    boxes = defaultdict(Resource)
    boxes["first"]
    count = 1
    # ]
    return count, list(released)


assert run() == (1, [])
assert released == ["resource"]
