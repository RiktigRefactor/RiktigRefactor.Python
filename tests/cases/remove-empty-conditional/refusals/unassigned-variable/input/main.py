def use(age):
    if age < 6:
        kind = None
    if kind is None:  # |if
        pass
    return 1


try:
    use(50)
except UnboundLocalError:
    raised = True
else:
    raised = False
assert raised
