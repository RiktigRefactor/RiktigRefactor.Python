import io
import logging

VERSION = "1.2"
STREAM = io.StringIO()


def double(number, times=1):
    return number * 2**times


def make_handler(stream, level=0):
    handler = logging.StreamHandler(stream)
    handler.setLevel(level)
    return handler


def describe(prefix):
    return f"{prefix}: real"


def unused_by_strings(width, height):
    area = width * height
    return area, VERSION


class Rows:
    def __init__(self, values):
        self.values = values
        self.added = []
        self.insert = lambda index, value: self.added.append((index, value))

    def __len__(self):
        return len(self.values)

    def __getitem__(self, index):
        return self.values[index]

    def results(self):
        return self.added


class Settings:
    def __init__(self, names):
        self.names = names
        self.keys = lambda: sorted(self.names)

    def __getitem__(self, name):
        return len(name)
