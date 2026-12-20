class Base:
    def name(self):
        return "base"


class Child(Base):
    def name(self):
        if 0:  # |if
            return super().name() + "!"
        return super().name()


assert Child().name() == "base"
