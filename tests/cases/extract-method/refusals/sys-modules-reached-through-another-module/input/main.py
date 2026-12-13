import os

import prices

module = os.sys.modules["prices"]
names = [name for name in vars(module) if name[0] != "_"]

assert names == ["price"]
