TAX = 1


class Order:
    @staticmethod
    def discount(amount):  # |discount
        return amount - TAX

    def label(self):
        return "order"
