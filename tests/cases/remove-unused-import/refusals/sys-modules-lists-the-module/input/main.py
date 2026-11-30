import sys

import helper  # |helper

assert any(name.startswith("hel") for name in sys.modules)
