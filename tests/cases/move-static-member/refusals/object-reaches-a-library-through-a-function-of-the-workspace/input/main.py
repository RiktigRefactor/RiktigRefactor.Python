import logging


class T:
    OTHER = 0


class Nothing:
    OTHER = 0

    @staticmethod
    def filter(record):  # |filter
        return False


def install(logger, filters):
    for chosen in filters:
        logger.addFilter(chosen)


log = logging.getLogger("x")
seen = logging.Handler()
seen.emit = lambda record: print(record.getMessage())
log.addHandler(seen)
available = {"nothing": Nothing()}
install(log, [available["nothing"]])
assert not log.filter(logging.makeLogRecord({"msg": "hello"}))
