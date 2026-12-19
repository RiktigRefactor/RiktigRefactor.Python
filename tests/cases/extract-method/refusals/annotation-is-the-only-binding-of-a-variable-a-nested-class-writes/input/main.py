def count_calls():
    # [
    calls: int
    print("counting")
    # ]

    class Recorder:
        nonlocal calls
        calls = 1

    return calls


assert count_calls() == 1
