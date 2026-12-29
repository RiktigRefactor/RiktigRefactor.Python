def totals(names) -> dict:  # |totals
    return {name: len(name) for name in names}


assert totals(["ab"]) == {"ab": 2}
