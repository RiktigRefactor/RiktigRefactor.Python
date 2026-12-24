class Log:
    def __init__(self):
        self.texts = []

    def write(self, text):  # |write
        self.texts.append(text)

    def start(self):
        self.write("start ")


log = Log()
log.start()
print("order", end="", file=log)
assert log.texts == ["start ", "order", ""] or log.texts == ["start ", "order"]
