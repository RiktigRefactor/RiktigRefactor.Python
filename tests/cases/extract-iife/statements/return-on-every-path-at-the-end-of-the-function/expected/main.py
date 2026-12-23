def shipping(weight, zones):
    base = weight * 2
    def _extracted1(zones, base, weight):
        for zone in zones:
            if zone > base:
                return zone
        if weight > 10:
            raise ValueError(weight)
        return base
    return _extracted1(zones, base, weight)


assert shipping(2, [1, 5]) == 5
assert shipping(2, [1, 3]) == 4
try:
    shipping(11, [])
    raise AssertionError("no error")
except ValueError as error:
    assert error.args == (11,)
