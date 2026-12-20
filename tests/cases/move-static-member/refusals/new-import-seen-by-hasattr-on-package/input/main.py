import pkg
import user

print(hasattr(pkg, 'b'))
assert not hasattr(pkg, 'b')
assert user.f() == 5
