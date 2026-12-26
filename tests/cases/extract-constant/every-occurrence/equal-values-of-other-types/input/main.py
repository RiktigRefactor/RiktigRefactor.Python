def limits():
    """The limit is 1."""
    return 1, True, 1.0, "1", 0x1, -1, f"1{2}"  # [1]#1


assert [type(limit) for limit in limits()][:4] == [int, bool, float, str]
assert limits()[3:] == ("1", 1, -1, "12")
