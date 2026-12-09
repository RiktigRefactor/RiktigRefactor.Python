def countdown(rounds):
    ticks = 0
    while rounds:
        rounds -= 1
        for _ in range(2):
            def _extracted1(ticks, rounds):
                ticks += 1
                print(rounds, ticks)
                return ticks
            ticks = _extracted1(ticks, rounds)
    return ticks


assert countdown(2) == 4
