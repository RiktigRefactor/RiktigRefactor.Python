class Sink:
    def __init__(self):
        self.name = "out.bin"  # [name]
        self.parts = []

    def write(self, data):
        self.parts.append(bytes(data))
        return len(data)

    def flush(self):
        pass
