def f(holder):
    held = holder["k"]
    del holder["k"]
    # [
    held = 0
    print("after", held)
    # ]
    return held


print(f({"k": 1}))
