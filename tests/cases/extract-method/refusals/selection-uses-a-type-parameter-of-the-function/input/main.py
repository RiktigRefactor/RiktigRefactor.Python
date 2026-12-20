def type_and_value[T](value: T):
    pair = (T, value)  # [(T, value)]
    return pair


assert type_and_value(1)[0].__name__ == "T"
