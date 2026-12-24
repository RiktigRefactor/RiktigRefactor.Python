import inspect

import pricing

[(name, function)] = inspect.getmembers(pricing, inspect.isfunction)
assert function(2, 3) == 6
