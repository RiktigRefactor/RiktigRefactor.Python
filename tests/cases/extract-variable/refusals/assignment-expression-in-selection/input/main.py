def first(numbers):
    return (head := numbers[0]) + head  # [(head := numbers[0])]


assert first([3]) == 6
