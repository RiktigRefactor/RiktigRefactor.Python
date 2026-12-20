import os
import sys

sys.path.insert(0, os.environ.get("EXTRA", "."))
import helper

assert helper.f() == "root"
