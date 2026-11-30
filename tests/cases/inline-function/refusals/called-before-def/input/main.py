def caller():
    return helper(2)  # |helper


try:
    caller()
    raised = False
except NameError:
    raised = True


def helper(x):
    return x + 1


assert raised
assert caller() == 3
