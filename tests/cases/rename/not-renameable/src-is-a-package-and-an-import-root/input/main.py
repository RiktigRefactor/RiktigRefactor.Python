import sys

sys.path.insert(0, "src")

from src.core import get
import core

assert get() == core.get()
