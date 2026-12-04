import os
import runpy
import sys

sys.path.insert(0, os.path.abspath("app"))
print(runpy.run_path("app/main.py")["result"])
