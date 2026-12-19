import sys

sys.path.insert(0, "lib2")
import helper

assert helper.f() == "lib2"
