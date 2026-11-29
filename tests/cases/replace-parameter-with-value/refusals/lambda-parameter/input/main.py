tag = lambda text, marker: marker + text  # |marker

assert tag("a", "*") == "*a"
