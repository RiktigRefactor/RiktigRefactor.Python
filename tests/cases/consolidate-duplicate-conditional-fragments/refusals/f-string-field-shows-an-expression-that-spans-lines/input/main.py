def show(flag):
    if flag:  # |if
        text = f"""{(1 +
        2)=}"""
    else:
        text = f"""{(1 +
        2)=}"""
    return text


assert show(True) == show(False) == "(1 +\n        2)=3"
