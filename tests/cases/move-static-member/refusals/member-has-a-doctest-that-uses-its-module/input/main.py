import doctest

import a
import b

results = [doctest.testmod(module) for module in (a, b)]
assert [result.failed for result in results] == [0, 0]
assert sum(result.attempted for result in results) == 1
