import os
import runpy

names = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib.py"))
functions = [value for name, value in names.items() if not name.startswith("_")]
assert [function(5, 3) for function in functions] == [2]
