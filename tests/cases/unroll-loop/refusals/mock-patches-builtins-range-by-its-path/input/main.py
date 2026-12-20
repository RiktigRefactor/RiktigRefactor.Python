from unittest import mock


def collect():
    out = []
    for value in range(2):  # |for
        out.append(value)
    return out


with mock.patch("builtins.range", lambda *arguments: [7]):
    assert collect() == [7]
