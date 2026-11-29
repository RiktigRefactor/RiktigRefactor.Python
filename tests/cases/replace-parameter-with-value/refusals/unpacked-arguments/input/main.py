def tag(text, marker):  # |marker
    return marker + text


assert tag("a", "*") == "*a"
assert tag(*("b", "*")) == "*b"
