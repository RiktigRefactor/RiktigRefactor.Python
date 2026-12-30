import prices

assert str(prices.Rounded()) == "2"
match prices:
    case object(override=_):
        raise AssertionError("the name is there")
