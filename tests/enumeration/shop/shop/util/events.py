class Bus:
    handlers = {}
    history = []

    @staticmethod
    def on(event, handler):
        Bus.handlers.setdefault(event, []).append(handler)

    @staticmethod
    def emit(event, *args):
        Bus.history.append(event)
        results = []
        for handler in Bus.handlers.get(event, ()):
            results.append(handler(*args))
        return results


def collector(limit):
    items = []
    dropped = 0
    try:
        while True:
            try:
                item = yield len(items)
            except KeyError as err:
                dropped += 1
                item = None
            if item is not None and len(items) < limit:
                items.append(item)
    finally:
        Bus.emit("closed", items, dropped)


def make_logger(prefix):
    lines = []
    count = 0

    def log(*parts):
        nonlocal count
        count += 1
        lines.append(prefix + str(count) + ":" + " ".join(str(p) for p in parts))
        return count

    def dump():
        return list(lines)

    return log, dump
