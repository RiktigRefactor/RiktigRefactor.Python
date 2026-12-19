import builtins

import lib

for name in ['zz']:
    setattr(builtins, name, 'builtin')
print(lib.get())
assert lib.get() == 'unset'
