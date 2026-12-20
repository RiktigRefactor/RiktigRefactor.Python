def f(holder):
    held = holder["k"]
    del holder["k"]
    # [
    held = 0
    print("after", held)
    # ]
    return held


assert f({"k": 1}) == 0
