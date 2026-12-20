from lib import Source
import events

events.trace.append("main")
from target import Target
import target

assert Target.LIMIT == 1
assert events.trace == ["main", "target runs"]
