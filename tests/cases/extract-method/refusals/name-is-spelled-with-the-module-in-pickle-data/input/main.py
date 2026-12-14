import pickle

import pricing

assert pricing.price(4) == 9
try:
    pickle.loads(b"cpricing\ndoubled\n.")
except AttributeError:
    found = False
else:
    found = True
assert not found
