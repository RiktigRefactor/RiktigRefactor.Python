class Base:
    def name(self):
        return "base"


class Derived(Base):
    def name(self):
        return "derived"

    def make(self):
        # [
        def parent_name():
            return super(__class__, self).name()

        return parent_name
        # ]


assert Derived().make()() == "base"
