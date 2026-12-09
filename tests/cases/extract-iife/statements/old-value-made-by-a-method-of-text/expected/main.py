def f(text):
    x = text.strip()
    def _extracted1():
        x = None
        print("after", x)
        return x
    x = _extracted1()
    return x


assert f(" a ") is None
