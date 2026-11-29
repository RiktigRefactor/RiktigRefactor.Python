def tag(text, marker):  # |marker
    return marker + text


alias = tag
assert tag("a", "*") == "*a"
assert alias("b", "*") == "*b"
