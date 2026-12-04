import pkg


class Fake:
    qq = 7


pkg.lib = Fake
print(pkg.lib.qq)
assert pkg.lib.qq == 7
