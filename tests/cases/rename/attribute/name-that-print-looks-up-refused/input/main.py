class Log:
    def __init__(self, lines):
        self.write = lines.append  # |write
        self.first = self.write


lines = []
print("hi", file=Log(lines))
assert lines[0] == "hi"
