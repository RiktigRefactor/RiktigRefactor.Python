def read_twice():
    count = 1
    first = count  # [count]#1
    count = 2
    return first, count


assert read_twice() == (1, 2)
