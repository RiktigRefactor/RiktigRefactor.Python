def extracted(value):
    return [value, value]

def identity[T](value: T) -> T:
    doubled = extracted(value)
    return doubled[0]


assert identity(1) == 1
