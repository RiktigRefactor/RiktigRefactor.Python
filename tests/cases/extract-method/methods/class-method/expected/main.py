def label_of(cls, name):
    return cls.prefix + ":" + name

class Base:
    prefix = "base"

    @classmethod
    def describe(cls, name):
        return label_of(cls, name)


class Child(Base):
    prefix = "child"


assert Base.describe("a") == "base:a"
assert Child.describe("b") == "child:b"
