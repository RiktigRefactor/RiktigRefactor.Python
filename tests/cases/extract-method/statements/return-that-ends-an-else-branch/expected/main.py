def extracted(number):
    rounded = number + 1
    return rounded

def next_even(number):
    if number % 2 == 0:
        return number
    else:
        return extracted(number)


assert [next_even(4), next_even(5)] == [4, 6]
