item = "global"


def first_item(items):
    try:
        seen = item
    except UnboundLocalError:
        seen = "unbound"
    # [
    for item in items:
        pass
    # ]
    return seen


assert first_item([1]) == "unbound"
