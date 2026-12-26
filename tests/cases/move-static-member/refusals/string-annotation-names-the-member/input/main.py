import typing


class Other:
    LOW = 0


class Item:
    KEEP = 0
    LEVELS = (1, 2)  # |LEVELS


def run(value: "typing.Literal[Item.LEVELS]" = 1):
    return value


assert typing.get_type_hints(run)["value"] == typing.Literal[1, 2]
