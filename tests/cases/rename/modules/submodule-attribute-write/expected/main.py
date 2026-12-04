import pkg

pkg.lib.zz = 5
print(pkg.lib.get())
assert pkg.lib.get() == 5
