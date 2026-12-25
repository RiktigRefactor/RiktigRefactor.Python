class Order:
    def total(self):  # |total
        return 3

    names = [name for name in list(locals()) if not name.startswith("_")]


assert len(Order.names) == 1
