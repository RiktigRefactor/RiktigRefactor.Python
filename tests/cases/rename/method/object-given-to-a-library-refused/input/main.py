import logging


class OnlyOrders:
    def filter(self, record):  # |filter
        return "order" in record.getMessage()


class Handler(logging.Handler):
    lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


logger = logging.getLogger("shop")
logger.propagate = False
logger.addHandler(Handler())
logger.addFilter(OnlyOrders())
logger.warning("an order")
logger.warning("a bill")
assert Handler.lines == ["an order"]
