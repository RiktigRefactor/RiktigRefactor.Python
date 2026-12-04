def first_error(fails):
    error = "none"
    for _ in range(1):
        try:
            if fails:
                raise ValueError
        except ValueError as error:
            break
    return fails or error  # [fails or error]


print(first_error(False), first_error(True))
assert first_error(True) is True
