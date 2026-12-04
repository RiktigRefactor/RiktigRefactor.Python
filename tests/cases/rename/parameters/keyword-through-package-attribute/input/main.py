import pkg

print(pkg.lib.f(qq=1))
assert pkg.lib.f(qq=1) == 1
