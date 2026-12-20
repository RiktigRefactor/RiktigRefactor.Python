def texts():
    out = []
    number = 1
    template = t"""{number}
        indented
"""
    out.append(template.strings)
    number = 2
    template = t"""{number}
        indented
"""
    out.append(template.strings)
    return out


assert texts() == [("", "\n        indented\n"), ("", "\n        indented\n")]
