import sys

sys.path[0:0] = ["lib2"]
import helper

assert helper.f() == "lib2"
