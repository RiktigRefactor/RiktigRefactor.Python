class Box[T]:
    def describe(self, amount):
        return (T.__name__, amount)  # [(T.__name__, amount)]


assert Box().describe(4) == ("T", 4)
