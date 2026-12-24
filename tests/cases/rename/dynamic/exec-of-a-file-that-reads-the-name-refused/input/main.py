import pathlib

import lib

namespace = {}
code = "from lib import *\n" + pathlib.Path("part.py").read_text()
exec(code, namespace)
assert namespace["result"] == 4
