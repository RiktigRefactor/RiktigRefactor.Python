import logging


class Seen:
    level = 0

    def __init__(self):
        self.handled = 0

    def handle(self, record):
        self.handled += 1

    def text(self):
        return str(self.handled)


seen = Seen()
log = logging.getLogger("x")
log.addHandler(seen)
log.warning("hi")
assert seen.text() == "1"
