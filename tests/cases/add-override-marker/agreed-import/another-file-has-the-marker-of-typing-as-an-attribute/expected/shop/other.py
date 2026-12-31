import typing


class Price:
    @typing.override
    def __repr__(self):
        return "price"

    def total(self):
        return 1
