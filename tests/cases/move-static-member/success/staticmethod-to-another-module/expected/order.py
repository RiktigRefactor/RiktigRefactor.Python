from pricing import Pricing
class Order:
    def total(self, qty):
        return Pricing.discount(qty)
