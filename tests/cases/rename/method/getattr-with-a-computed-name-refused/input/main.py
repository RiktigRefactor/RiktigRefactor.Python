class Order:
    def total(self):  # |total
        return 3



assert getattr(Order(), "".join(["to", "tal"]))() == 3
