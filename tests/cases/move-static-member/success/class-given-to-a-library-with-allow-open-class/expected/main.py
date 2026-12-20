import logging


class T:
    OTHER = 0
    LIMIT = 3


class Nothing:
    def filter(self, record):
        return len(record.getMessage()) > T.LIMIT


log = logging.getLogger("x")
log.addFilter(Nothing())
assert not log.filter(logging.makeLogRecord({"msg": "hi"}))
