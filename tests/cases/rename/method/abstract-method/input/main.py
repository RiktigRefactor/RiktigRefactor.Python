import abc


class Item(abc.ABC):
    @abc.abstractmethod
    def total(self):  # |total
        ...


class Book(Item):
    def total(self):
        return 3


assert Book().total() == 3
