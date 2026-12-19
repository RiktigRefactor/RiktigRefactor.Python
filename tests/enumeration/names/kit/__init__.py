from . import parts

version = "1.0"
tools = None


class fallback:
    @staticmethod
    def area(width, height):
        return -(width * height)


def __getattr__(name):
    if name == "lazy_part":
        return fallback
    raise AttributeError(name)
