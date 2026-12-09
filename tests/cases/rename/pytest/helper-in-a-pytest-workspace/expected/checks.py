def compute_total(values):
    return sum(values)


def test_one():
    assert compute_total([1, 2]) == 3
