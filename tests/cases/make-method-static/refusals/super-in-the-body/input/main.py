class Base:
    def describe(self):
        return "base"


class Order(Base):
    def describe(self):  # |describe
        return super().describe() + "!"

    def show(self):
        return self.describe()


assert Order().show() == "base!"
