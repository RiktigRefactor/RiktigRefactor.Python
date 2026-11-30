import os


def separator():
    if 0:  # |if
        import os
    return os.sep


try:
    separator()
    outcome = "returned"
except UnboundLocalError:
    outcome = "unbound"
assert outcome == "unbound"
