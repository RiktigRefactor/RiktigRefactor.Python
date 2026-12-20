def pick(flag):
    label = "start"
    if flag:
        label = "on"  # |label
        shown = label.upper()
        label = shown + "!"
    return label


assert pick(True) == "ON!"
assert pick(False) == "start"
