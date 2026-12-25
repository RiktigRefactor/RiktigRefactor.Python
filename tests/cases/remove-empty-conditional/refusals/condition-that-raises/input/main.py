def cost(item):
    if item.quality > 0:  # |if
        pass
    return 1


try:
    cost(None)
except AttributeError:
    raised = True
else:
    raised = False
assert raised
