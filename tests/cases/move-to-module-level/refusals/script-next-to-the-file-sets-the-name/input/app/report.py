import prices

prices.with_fee = lambda amount: 0
assert prices.total(1) == 2
