class Order:
    def total(self):  # |total
        return 3



assert getattr(Order(), "total")() == 3
