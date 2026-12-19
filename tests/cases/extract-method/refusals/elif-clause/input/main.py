def sign(number):
    result = 0
    if number > 0:
        result = 1
    # [
    elif number < 0:
        result = -1
    # ]
    return result


print(sign(-3), sign(0), sign(3))
assert [sign(-3), sign(0), sign(3)] == [-1, 0, 1]
