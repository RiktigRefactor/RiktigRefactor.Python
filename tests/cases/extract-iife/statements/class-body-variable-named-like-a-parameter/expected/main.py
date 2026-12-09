size = 100


def sizes(size):
    size = size + 1
    def _extracted1(size):
        class Box:
            size = size

            def outer(self):
                return size

        result = Box.size, Box().outer()
        return result
    result = _extracted1(size)
    return result


assert sizes(2) == (100, 3)
