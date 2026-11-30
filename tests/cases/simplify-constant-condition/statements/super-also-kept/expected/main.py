class Base:
    def name(self):
        return "base"


class Child(Base):
    def name(self):
        return super().name()


assert Child().name() == "base"
