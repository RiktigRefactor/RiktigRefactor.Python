def show(flag):
    if flag:
        pass
    else:
        pass
    text = f"""{(1 +
        2)=}"""
    return text


assert show(True) == show(False) == "(1 +\n        2)=3"
