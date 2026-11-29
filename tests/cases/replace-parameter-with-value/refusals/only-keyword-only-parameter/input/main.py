def tag(text, *, marker):  # |marker
    return marker + text


assert tag("a", marker="*") == "*a"
