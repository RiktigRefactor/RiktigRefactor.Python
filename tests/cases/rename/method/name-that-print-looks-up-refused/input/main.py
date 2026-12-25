class Log:
    def __init__(self):
        self.lines = []

    def write(self, text):  # |write
        self.lines.append(text)


log = Log()
print("x", end="", file=log)
assert log.lines == ["x", ""] or log.lines == ["x"]
