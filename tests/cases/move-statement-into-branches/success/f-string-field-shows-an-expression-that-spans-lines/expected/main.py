def show(flag):
    if flag:
        n = 1
        text = f"""{(n +
    2)=}""".strip()
    else:
        n = 2
        text = f"""{(n +
    2)=}""".strip()
    return text


assert show(True).endswith("2)=3") and show(False).endswith("2)=4")
