import logging.handlers


class Lines:
    def __init__(self):
        self.records = []

    def put_nowait(self, record):  # |put_nowait
        self.records.append(record)

    def start(self):
        self.put_nowait("start")


lines = Lines()
lines.start()
handler = logging.handlers.QueueHandler(lines)
handler.emit(logging.makeLogRecord({"msg": "order"}))
assert len(lines.records) == 2
