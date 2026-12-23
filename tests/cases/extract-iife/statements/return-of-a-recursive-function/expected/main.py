def countdown_from(step):
    def _extracted1(step):
        def countdown(number):
            if number <= 0:
                return [0]
            return [number, *countdown(number - step)]

        return countdown
    return _extracted1(step)


countdown = countdown_from(2)
other = countdown_from(1)
assert countdown(5) == [5, 3, 1, 0]
assert other(2) == [2, 1, 0]
