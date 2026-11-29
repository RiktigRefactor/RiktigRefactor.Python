calls = []


def describe(points):
    if points > 3:
        calls.append("high")
        # The comment stays.
        text = (
            "many "
            + str(points)
        )
    else:
        text = {
            0: "none",
        }.get(points, "some")
    return text  # |text


assert describe(4) == "many 4"
assert describe(0) == "none"
assert describe(2) == "some"
assert calls == ["high"]
