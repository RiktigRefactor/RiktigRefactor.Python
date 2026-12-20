import target
from lib import Source

assert Source.make().__annotations__ == {"size": int}
print(Source.make().__annotations__)
