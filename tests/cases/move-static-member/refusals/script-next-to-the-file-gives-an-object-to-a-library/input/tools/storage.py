class Defaults:
    level = 9


class Sink:
    kind = "sink"
    name = "out.bin"  # |name

    def __init__(self):
        self.parts = []

    def write(self, data):
        self.parts.append(bytes(data))
        return len(data)

    def flush(self):
        pass
