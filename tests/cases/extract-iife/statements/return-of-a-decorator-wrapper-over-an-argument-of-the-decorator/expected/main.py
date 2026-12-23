def repeated(times):
    def decorate(function):
        def _extracted1(times, function):
            def wrapper(value):
                for _ in range(times):
                    value = function(value)
                return value

            return wrapper
        return _extracted1(times, function)

    return decorate


@repeated(3)
def double(number):
    return number * 2


@repeated(1)
def increment(number):
    return number + 1


assert double(1) == 8
assert increment(1) == 2
