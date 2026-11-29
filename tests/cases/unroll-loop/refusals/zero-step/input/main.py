raised = False
try:
    for index in range(0, 3, 0):  # |for
        pass
except ValueError:
    raised = True

assert raised
