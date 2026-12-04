import logging


class T:
    OTHER = 0


class Short:
    OTHER = 0

    @staticmethod
    def format(record):  # |format
        return "short"


class Handler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.formatter = Short()


assert Handler().format(logging.makeLogRecord({"msg": "hello"})) == "short"
