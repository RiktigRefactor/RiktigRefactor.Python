import os
import sys

sys.path.insert(0, os.getcwd())
import tools
# [
__package__ = "tools"
from .sizes import SIZE
# ]
assert SIZE == 3
