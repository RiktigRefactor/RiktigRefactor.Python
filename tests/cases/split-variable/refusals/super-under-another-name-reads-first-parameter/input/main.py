parent_of = super


class Base:
    def who(self):
        return type(self).__name__


class Child(Base):
    def who(self):
        self = Other()  # |self
        assert __class__ is Child
        return parent_of().who()


class Other(Child):
    pass


assert Child().who() == "Other"
