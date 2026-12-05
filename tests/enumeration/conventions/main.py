import bisect
import io
import logging.config

import parts
from parts import double

released = []


class Resource:
    size = 10

    def __init__(self, label):
        self.label = label

    def __del__(self):
        released.append(self.label)


def configure(out):
    handlers = {
        "by_path": {"()": "parts.make_handler", "stream": "ext://parts.STREAM", "level": 10},
        "by_value": {"()": parts.make_handler, "stream": out},
    }
    logging.config.dictConfig({"version": 1, "handlers": handlers, "root": {"handlers": list(handlers), "level": "INFO"}})


def share(divisor):
    resource = Resource(divisor)
    kept = None
    try:
        portion = resource.size // divisor
        print("portion", portion)
    except ZeroDivisionError as error:
        kept = str(error)
        resource = None
        print(kept, released)
    return kept, list(released)


def share_again(divisors):
    portions = []
    for divisor in divisors:
        holder = Resource(divisor)
        try:
            portions.append(holder.size // divisor)
        except ZeroDivisionError:
            portions.append(None)
        print(portions, released)
    return portions


def options(**given):
    return given


out = io.StringIO()
configure(out)
logging.info("logged")
print(repr(out.getvalue()), repr(parts.STREAM.getvalue()))
print("version {0.VERSION} {m.VERSION}".format(parts, m=parts))
print(parts.describe("first"))
print(double(number=3, times=2))
rows = parts.Rows([1, 5])
bisect.insort(rows, 3)
print(rows.results())
print(options(**parts.Settings(["debug", "log"])))
print(parts.unused_by_strings(2, height=3))
print(share(0), share(5))
print(share_again([0, 2]))
