class Model:
    def __init_subclass__(cls):
        cls.names = list(getattr(cls, "__annotations__", {}))


class Order(Model):
    count: int = 0  # |count


assert Order.count == 0
