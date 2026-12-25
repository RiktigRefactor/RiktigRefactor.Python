def make_base():
    class Base:
        def run(self):
            return self.total()

    return Base


class Order(make_base()):
    def total(self):  # |total
        return 3


assert Order().run() == 3
