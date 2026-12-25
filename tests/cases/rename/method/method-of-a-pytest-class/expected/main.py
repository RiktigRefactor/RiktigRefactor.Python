class TestOrder:
    def check_total(self):
        assert self.make() == 3

    def make(self):
        return 3


TestOrder().check_total()
