class Order:
    def total(self):  # |total
        return 3



assert len([n for n in dir(Order()) if n.startswith("t")]) == 1
