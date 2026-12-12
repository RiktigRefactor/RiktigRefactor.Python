class Account:
    def __init__(self):
        self.__fee = 5

    def charge(self, amount):
        return amount + self.__fee  # [amount + self.__fee]


assert Account().charge(1) == 6
