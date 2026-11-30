import events
from shop import total

assert total([1, 2]) == 3
assert events.loaded == ["shop"]
