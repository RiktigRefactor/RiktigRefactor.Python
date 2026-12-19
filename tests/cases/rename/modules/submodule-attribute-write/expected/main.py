import pkg

pkg.lib.zz = 5
assert pkg.lib.get() == 5
