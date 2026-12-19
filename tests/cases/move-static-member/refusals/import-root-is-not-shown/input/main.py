import runpy
import sys

sys.path.insert(0, "lib")
assert runpy.run_module("pkg.user")["show"]() == 5
print("shown")
