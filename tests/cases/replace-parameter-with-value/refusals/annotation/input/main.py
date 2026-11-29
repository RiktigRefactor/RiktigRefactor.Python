def tag(text, marker: str):  # |marker
    return marker + text


assert tag("a", "*") == "*a"
