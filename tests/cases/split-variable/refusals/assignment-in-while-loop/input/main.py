def f():
    count = 0
    rounds = 0
    while count < 3:
        rounds += 1
        if rounds:
            count = count + 1  # |count
    return rounds


assert f() == 3
