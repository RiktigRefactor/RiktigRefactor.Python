class C:
    'cls'

    def m(self, d=__doc__):  # [__doc__]
        return d


print(C().m())
assert C().m() == 'cls'
