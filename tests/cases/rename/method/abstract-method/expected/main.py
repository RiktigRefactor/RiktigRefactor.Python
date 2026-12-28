import abc


class Item(abc.ABC):
    @abc.abstractmethod
    def amount(self):
        ...


class Book(Item):
    def amount(self):
        return 3


assert Book().amount() == 3
