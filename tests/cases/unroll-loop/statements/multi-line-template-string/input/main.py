def texts():
    out = []
    for number in [1, 2]:  # |for
        template = t"""{number}
        indented
"""
        out.append(template.strings)
    return out


assert texts() == [("", "\n        indented\n"), ("", "\n        indented\n")]
