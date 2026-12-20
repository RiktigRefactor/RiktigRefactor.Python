from lib import __dict__ as namespace_of_lib

assert namespace_of_lib["du" + "mp"].__module__ == "lib"
