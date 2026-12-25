class TestOrder:
    def test_total(self):  # |test_total
        assert self.make() == 3

    def make(self):
        return 3


TestOrder().test_total()
