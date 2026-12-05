import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib2"))
from helper import f

assert f() == "lib2"
