class Price:
    class Rules:
        doubled = True

    def total(self, amount):
        return amount * 2 + 1  # [amount * 2]


assert Price().total(4) == 9
assert Price.Rules.doubled
