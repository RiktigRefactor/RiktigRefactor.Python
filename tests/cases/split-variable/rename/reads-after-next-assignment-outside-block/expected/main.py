def pick(flag):
    label = "start"
    if flag:
        on = "on"
        shown = on.upper()
        label = shown + "!"
    return label


assert pick(True) == "ON!"
assert pick(False) == "start"
