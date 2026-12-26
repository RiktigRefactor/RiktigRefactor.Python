def halvings(number):
    count = 0
    if number > 0:
        def _extracted1(number, count):
            while True:
                if number == 1:
                    return count
                number = number // 2
                count += 1
        return _extracted1(number, count)
    return None


assert [halvings(8), halvings(1), halvings(0)] == [3, 0, None]
