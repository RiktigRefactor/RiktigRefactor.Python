class Model:
    def __init_subclass__(cls):
        cls.names = list(getattr(cls, "__annotations__", {}))


class Order(Model):
    count: object = 0


assert Order.count == 0
