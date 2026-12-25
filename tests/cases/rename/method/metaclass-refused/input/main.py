class Meta(type):
    def __new__(mcls, name, bases, namespace):
        namespace["names"] = [n for n in namespace if not n.startswith("_")]
        return super().__new__(mcls, name, bases, namespace)


class Order(metaclass=Meta):
    def total(self):  # |total
        return 3


assert Order.names == ["total"]
