def f(text):
    x = text.strip()
    # [
    x = None
    print("after", x)
    # ]
    return x


assert f(" a ") is None
