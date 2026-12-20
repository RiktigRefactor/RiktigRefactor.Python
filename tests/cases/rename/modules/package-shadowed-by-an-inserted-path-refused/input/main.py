import sys

sys.path.insert(0, "lib2")
import pk

assert pk.f() == "lib2"
