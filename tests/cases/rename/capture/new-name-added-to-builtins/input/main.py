import builtins

import lib

builtins.zz = 'builtin'
print(lib.get())
assert lib.get() == 'unset'
