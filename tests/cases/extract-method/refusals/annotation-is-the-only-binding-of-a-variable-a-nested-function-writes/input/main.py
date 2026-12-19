def count_calls():
    # [
    calls: int
    print("counting")
    # ]

    def record():
        nonlocal calls
        calls = 1

    record()
    return calls


assert count_calls() == 1
