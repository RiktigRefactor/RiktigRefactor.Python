released = []


class Resource:
    def __del__(self):
        released.append("resource")


def run():
    # [
    box = []
    (lambda target: target.append(Resource()))(box)
    count = 1
    # ]
    return count, list(released)


assert run() == (1, [])
assert released == ["resource"]
