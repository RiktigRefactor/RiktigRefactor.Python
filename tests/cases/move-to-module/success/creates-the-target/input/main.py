import json


def dump(value):  # |dump
    return json.dumps(value)


assert dump([1]) == "[1]"
