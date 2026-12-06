class Box(object):
    def __init__(self, size):
        self.width = size


size = 3
assert Box(size).width == 3
