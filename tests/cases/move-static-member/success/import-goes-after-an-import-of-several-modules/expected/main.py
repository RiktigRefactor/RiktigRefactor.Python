from lib import Source
import events
import first, target
from target import Target

assert Target.LIMIT == 1
assert events.trace == ["first runs", "target runs"]
