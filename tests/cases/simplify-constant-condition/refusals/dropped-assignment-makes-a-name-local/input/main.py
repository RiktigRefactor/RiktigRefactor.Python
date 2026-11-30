count = 1


def read():
    if 0:  # |if
        count = 2
    return count


try:
    read()
    outcome = "returned"
except UnboundLocalError:
    outcome = "unbound"
assert outcome == "unbound"
