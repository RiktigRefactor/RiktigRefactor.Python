import types

import user

user.S = types.SimpleNamespace(K=8)
print(user.f())
assert user.f() == 8
