from lib import Source
import events

events.trace.append("main")
import target

assert Source.LIMIT == 1
assert events.trace == ["main", "target runs"]
