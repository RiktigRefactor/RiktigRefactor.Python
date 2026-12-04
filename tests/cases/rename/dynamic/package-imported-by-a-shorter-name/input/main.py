import sys

sys.path.insert(0, "lib")
import pkg

pkg.core.counter = 5
assert pkg.core.get() == 5
print(pkg.core.get())
