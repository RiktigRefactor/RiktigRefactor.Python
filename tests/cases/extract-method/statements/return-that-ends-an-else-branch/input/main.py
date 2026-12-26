def next_even(number):
    if number % 2 == 0:
        return number
    else:
        # [
        rounded = number + 1
        return rounded
        # ]


assert [next_even(4), next_even(5)] == [4, 6]
