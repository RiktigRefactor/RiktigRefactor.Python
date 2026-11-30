def doubled(value):
    result = value * 2
    return result


class Config:
    size = doubled(3)  # |doubled


assert Config.size == 6
assert not hasattr(Config, "result")
