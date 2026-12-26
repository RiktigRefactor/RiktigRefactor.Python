LIMIT = 1


def limits():
    """The limit is 1."""
    return LIMIT, True, 1.0, "1", LIMIT, -LIMIT, f"1{2}"


assert [type(limit) for limit in limits()][:4] == [int, bool, float, str]
assert limits()[3:] == ("1", LIMIT, -LIMIT, "12")
