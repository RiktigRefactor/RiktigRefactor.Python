import datetime


class Days(datetime.timedelta):
    def __new__(cls, days=0):  # |days
        return super().__new__(cls, days)


assert Days(2).days == 2
