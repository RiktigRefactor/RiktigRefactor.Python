import logging


class Seen:
    def __init__(self):
        self.level = 0  # |level
        self.messages = []

    def handle(self, record):
        self.messages.append(record.getMessage())


seen = Seen()
log = logging.getLogger("x")
log.addHandler(seen)
log.warning("hi")
assert seen.messages == ["hi"]
