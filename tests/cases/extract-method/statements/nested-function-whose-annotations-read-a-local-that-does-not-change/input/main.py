def add_one(kind, number):
    # [
    def convert(value: kind) -> kind:
        return kind(value) + 1

    result = (convert(number), convert.__annotations__)
    # ]
    return result


assert add_one(int, "2") == (3, {"value": int, "return": int})
