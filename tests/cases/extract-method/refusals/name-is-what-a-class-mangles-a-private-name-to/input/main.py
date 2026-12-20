import pricing


class Shop:
    def has_discount(self):
        try:
            pricing.__doubled
        except AttributeError:
            return False
        return True


assert pricing.price(4) == 9
assert not Shop().has_discount()
