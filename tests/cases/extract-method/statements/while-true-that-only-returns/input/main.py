def halvings(number):
    count = 0
    if number > 0:
        # [
        while True:
            if number == 1:
                return count
            number = number // 2
            count += 1
        # ]
    return None


assert [halvings(8), halvings(1), halvings(0)] == [3, 0, None]
