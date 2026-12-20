import typing

import pricing
import report

assert pricing.price(4) == 9
assert typing.get_type_hints(report.describe) == {"amount": int}
