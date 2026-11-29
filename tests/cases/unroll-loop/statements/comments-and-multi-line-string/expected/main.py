def texts():
    out = []
    number = 1
    # one entry per number
    out.append(f"""{number}
    indented
""")
    number = 2
    # one entry per number
    out.append(f"""{number}
    indented
""")
    return out


assert texts() == ["1\n    indented\n", "2\n    indented\n"]
