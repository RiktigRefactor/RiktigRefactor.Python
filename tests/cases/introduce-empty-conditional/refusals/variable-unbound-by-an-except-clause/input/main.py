def use():
    error = None
    try:
        raise ValueError
    except ValueError as error:
        pass
    result = 1  # |result
    return result


assert use() == 1
