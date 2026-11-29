ran = False
for index in range(3, 1):  # |for
    ran = True

assert not ran
try:
    index
    assigned = True
except NameError:
    assigned = False
assert not assigned
