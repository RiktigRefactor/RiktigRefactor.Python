class Order:
    def total(self):  # |total
        return 3



match Order():
    case Order(total=found):
        assert found() == 3
    case _:
        raise AssertionError
