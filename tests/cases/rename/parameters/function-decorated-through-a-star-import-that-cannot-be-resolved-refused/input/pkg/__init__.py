from .functoolz import *
from . import functoolz

for _name in functoolz.__all__:
    globals()[_name] = getattr(functoolz, _name)
