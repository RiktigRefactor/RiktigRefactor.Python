import settings
from shop import total

print(settings.size, total.double())
assert (settings.size, total.double()) == (3, 10)
