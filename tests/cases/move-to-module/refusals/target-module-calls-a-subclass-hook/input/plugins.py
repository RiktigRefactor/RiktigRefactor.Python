def register(cls):
    raise RuntimeError(cls.__name__)


class Plugin:
    __init_subclass__ = register


class Csv(Plugin):
    pass
