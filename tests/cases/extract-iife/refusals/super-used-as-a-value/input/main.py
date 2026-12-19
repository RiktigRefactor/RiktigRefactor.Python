class Base:
    def name(self):
        return "base"


class Derived(Base):
    def name(self):
        parent = super
        return parent().name()  # [parent()]


print(Derived().name())
assert Derived().name() == "base"
