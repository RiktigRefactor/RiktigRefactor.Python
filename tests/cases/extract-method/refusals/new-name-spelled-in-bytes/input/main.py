import pickle


def f(a, b):
    return a + b  # [a + b]


assert f(1, 2) == 3
try:
    pickle.loads(b"\x80\x04\x8c\x08__main__\x8c\x03add\x93.")
except AttributeError:
    found = False
else:
    found = True
assert not found
