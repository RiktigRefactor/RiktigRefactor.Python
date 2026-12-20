class Base:
    def who(self):
        return type(self).__name__


class Child(Base):
    def who(self):
        self = Other()  # |self
        return [super().who() for _ in range(1)]


class Other(Child):
    pass


assert Child().who() == ["Other"]
