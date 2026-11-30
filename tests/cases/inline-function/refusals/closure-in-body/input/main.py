def make(value):
    return lambda: value


def makers():
    result = []
    for i in range(3):
        function = make(i)  # |make
        result.append(function)
    return [function() for function in result]


assert makers() == [0, 1, 2]
