def check():
    if None < None:  # |if
        return "less"
    return "not less"


try:
    check()
    raised = False
except TypeError:
    raised = True
assert raised
