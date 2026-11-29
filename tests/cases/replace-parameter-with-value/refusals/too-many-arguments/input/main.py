def tag(text, marker):  # |marker
    return marker + text


assert tag("a", "*") == "*a"
try:
    tag("b", "*", "extra")
    raised = False
except TypeError:
    raised = True
assert raised
