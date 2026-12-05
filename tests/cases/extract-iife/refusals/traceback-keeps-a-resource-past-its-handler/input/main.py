released = []


class Resource:
    size = 10

    def __del__(self):
        released.append("resource")


def share(divisor):
    resource = Resource()
    try:
        return resource.size // divisor  # [resource.size // divisor]
    except ZeroDivisionError:
        resource = None
        return list(released)


assert share(0) == ["resource"]
