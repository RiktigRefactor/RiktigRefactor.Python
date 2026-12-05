import weakref


class Account:
    pass


class Registry:
    def __init__(self, account):
        self.items = lambda: [("first", account)]  # |items


account = Account()
accounts = weakref.WeakValueDictionary()
accounts.update(Registry(account))
assert list(accounts) == ["first"]
