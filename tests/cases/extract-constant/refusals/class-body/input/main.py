class Prepared(type):
    @classmethod
    def __prepare__(metacls, name, bases):
        return {"LIMIT": 99}


class Box(metaclass=Prepared):
    size = 10  # [10]


assert Box.size == 10
