import user

user.f = lambda qq: qq * 10
print(user.g())
assert user.g() == 10
