def helper():  # |helper
    return 1


result = eval("[f for n, f in list(globals().items()) if n[:4] == 'help'][0]()")
assert result == 1
