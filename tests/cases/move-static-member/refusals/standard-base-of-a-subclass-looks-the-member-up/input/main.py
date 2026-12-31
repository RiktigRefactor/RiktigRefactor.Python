import json


class Target:
    J = 2


class Compact:
    K = 1
    item_separator = ","  # |item_separator


class Enc(Compact, json.JSONEncoder):
    pass


assert json.dumps([1, 2], cls=Enc) == "[1,2]"
