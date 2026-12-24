import lib

match lib:
    case object(subtract=found):
        pass
assert found(5, 3) == 2
