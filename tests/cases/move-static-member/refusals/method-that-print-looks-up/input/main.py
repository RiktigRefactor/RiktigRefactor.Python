class Target:
    OTHER = 1


class Log:
    LINES = []

    @staticmethod
    def write(text):  # |write
        Log.LINES.append(text)


print("hi", file=Log())
assert Log.LINES[0] == "hi"
