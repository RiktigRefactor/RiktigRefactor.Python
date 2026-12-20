def countdown(rounds):
    ticks = 0
    while rounds:
        rounds -= 1
        for _ in range(2):
            # [
            ticks += 1
            print(rounds, ticks)
            # ]
    return ticks


assert countdown(2) == 4
