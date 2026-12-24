class Account:
    def __init__(self):
        self.__balance = 5

    def reader(self):
        # [
        def read():
            return self.__balance

        return read
        # ]


assert Account().reader()() == 5
