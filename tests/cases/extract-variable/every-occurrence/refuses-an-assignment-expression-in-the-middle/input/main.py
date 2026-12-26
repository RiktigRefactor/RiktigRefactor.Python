def report(size):
    return [size, (size := 5), size]  # [size]#1


assert report(1) == [1, 5, 5]
