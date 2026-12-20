calls = []


def helper():  # |helper
    calls.append(1)


def test_one():
    assert calls == []
