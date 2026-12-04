size = 100


def sizes(size):
    size = size + 1
    # [
    class Box:
        size = size

        def outer(self):
            return size

    result = Box.size, Box().outer()
    # ]
    return result


print(sizes(2))
assert sizes(2) == (100, 3)
