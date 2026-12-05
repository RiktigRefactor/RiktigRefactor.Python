def f(holder):
    held = holder["k"]
    del holder["k"]
    def _extracted1():
        held = 0
        print("after", held)
        return held
    held = _extracted1()
    return held


print(f({"k": 1}))
