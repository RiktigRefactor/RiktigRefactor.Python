def texts():
    out = []
    for number in [1, 2]:  # |for
        # one entry per number
        out.append(f"""{number}
    indented
""")
    return out


assert texts() == ["1\n    indented\n", "2\n    indented\n"]
