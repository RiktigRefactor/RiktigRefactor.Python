import typing

import pricing
import report

assert pricing.price(4) == 9
try:
    typing.get_type_hints(report.describe)
except NameError:
    resolved = False
else:
    resolved = True
assert not resolved
