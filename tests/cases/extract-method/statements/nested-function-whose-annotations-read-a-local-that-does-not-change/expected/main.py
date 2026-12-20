def extracted(kind, number):
    def convert(value: kind) -> kind:
        return kind(value) + 1

    result = (convert(number), convert.__annotations__)
    return result

def add_one(kind, number):
    result = extracted(kind, number)
    return result


assert add_one(int, "2") == (3, {"value": int, "return": int})
