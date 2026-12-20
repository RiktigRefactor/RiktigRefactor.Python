from lib import Source
import events
import first, target

assert Source.LIMIT == 1
assert events.trace == ["first runs", "target runs"]
