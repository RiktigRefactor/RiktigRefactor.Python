import logging


class Seen:
    level = 0

    def __init__(self):
        self.count = 0  # |count

    def handle(self, record):
        self.count += 1

    def text(self):
        return str(self.count)


seen = Seen()
log = logging.getLogger("x")
log.addHandler(seen)
log.warning("hi")
assert seen.text() == "1"
