def totals(names) -> "dict[str, object]":
    return {name: len(name) for name in names}


assert totals(["ab"]) == {"ab": 2}
