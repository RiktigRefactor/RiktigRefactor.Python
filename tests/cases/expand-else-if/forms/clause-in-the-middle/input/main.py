def text(kind):
    if kind == 1:
        return "one"
    elif kind == 2:  # |elif
        return """two
    lines"""
    elif kind == 3:
        return "three"
    else:
        return ""


assert [text(1), text(2), text(3), text(4)] == ["one", "two\n    lines", "three", ""]
