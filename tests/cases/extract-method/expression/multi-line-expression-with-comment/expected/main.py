def extracted(first, second, third):
    return (first
        + second  # the middle one
        + third)

def combine(first, second, third):
    return (
        extracted(first, second, third)
    )


assert combine(1, 2, 3) == 6
