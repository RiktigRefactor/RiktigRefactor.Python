import prices
from prices import with_fee

prices.FEE = 0
assert with_fee(1) == 12346
