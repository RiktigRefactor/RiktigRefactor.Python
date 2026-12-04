import logging


class T:
    OTHER = 0


class Nothing:
    LIMIT = 3  # |LIMIT

    def filter(self, record):
        return len(record.getMessage()) > Nothing.LIMIT


log = logging.getLogger("x")
log.addFilter(Nothing())
assert not log.filter(logging.makeLogRecord({"msg": "hi"}))
