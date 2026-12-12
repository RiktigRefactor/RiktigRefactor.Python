class Base:
    prefix = "base"

    @classmethod
    def describe(cls, name):
        return cls.prefix + ":" + name  # [cls.prefix + ":" + name]


class Child(Base):
    prefix = "child"


assert Base.describe("a") == "base:a"
assert Child.describe("b") == "child:b"
