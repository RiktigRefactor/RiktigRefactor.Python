def subtract(a, b):  # |subtract
    return a - b


class Meta(type):
    def __prepare__(name, bases):
        return {"subtract": pow}


class Constants(metaclass=Meta):
    EIGHT = subtract(2, 3)


assert Constants.EIGHT == 8
