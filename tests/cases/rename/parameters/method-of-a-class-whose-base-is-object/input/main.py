class Box(object):
    def __init__(self, width):  # |width
        self.width = width


size = 3
assert Box(size).width == 3
