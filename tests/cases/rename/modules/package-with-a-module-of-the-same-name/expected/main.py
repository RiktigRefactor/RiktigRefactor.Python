import settings
from shop import total

print(settings.length, total.double())
assert (settings.length, total.double()) == (3, 10)
