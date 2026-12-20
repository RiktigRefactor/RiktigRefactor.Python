class Base:
    def name(self):
        return "base"


class Derived(Base):
    def name(self):
        return super().name()  # [super]


print(Derived().name())
assert Derived().name() == "base"
