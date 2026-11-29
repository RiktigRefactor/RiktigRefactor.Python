def create(cls):  # |create
    return object.__new__(cls)


class Game:
    def __new__(cls):
        return create(cls)


assert Game() is not None
