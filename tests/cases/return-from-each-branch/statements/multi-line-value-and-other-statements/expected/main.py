calls = []


def describe(points):
    if points > 3:
        calls.append("high")
        # The comment stays.
        return (
            "many "
            + str(points)
        )
    else:
        return {
            0: "none",
        }.get(points, "some")


assert describe(4) == "many 4"
assert describe(0) == "none"
assert describe(2) == "some"
assert calls == ["high"]
