import pkg

pkg.lib.qq = 5
print(pkg.lib.get())
assert pkg.lib.get() == 5
