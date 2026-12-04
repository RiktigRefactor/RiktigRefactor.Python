import functools

open = functools.partial(open, mode='r')  # |open
print(open.keywords)
assert open.keywords == {'mode': 'r'}
