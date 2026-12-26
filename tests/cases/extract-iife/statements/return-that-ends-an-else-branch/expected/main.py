def next_even(number):
    if number % 2 == 0:
        return number
    else:
        def _extracted1(number):
            rounded = number + 1
            return rounded
        return _extracted1(number)


assert [next_even(4), next_even(5)] == [4, 6]
