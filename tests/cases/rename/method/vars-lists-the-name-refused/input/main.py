class Order:
    def total(self):  # |total
        return 3



assert len([n for n in vars(Order) if n.startswith("t")]) == 1
