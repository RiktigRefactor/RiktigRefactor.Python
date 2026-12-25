class Prices:
    CURRENCY = "SEK"


class Orders:
    LIMIT = 5

    @staticmethod
    def rounded(amount):  # |rounded
        return round(amount)
