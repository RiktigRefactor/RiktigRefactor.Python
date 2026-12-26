import json


class Encoder(json.JSONEncoder):
    def total(self) -> int:  # |total
        return 1


def show(encoder: Encoder) -> int:
    return encoder.total()


assert show(Encoder()) == 1
