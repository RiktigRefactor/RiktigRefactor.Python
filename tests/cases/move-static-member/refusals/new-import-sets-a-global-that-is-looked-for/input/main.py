import pkg.user

print(hasattr(pkg.user, 'T'))
assert not hasattr(pkg.user, 'T')
assert pkg.user.f() == 5
