def text(kind):
    if kind == 1:
        return "one"
    elif kind == 2:
        return """two
            lines"""
    return ""


assert text(2).splitlines()[1] == " " * 12 + "lines"
