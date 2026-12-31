import sys
import types

base = 1  # |base


class Conf(types.ModuleType):
    @property
    def level(self):
        return 99


sys.modules[__name__].__class__ = Conf
