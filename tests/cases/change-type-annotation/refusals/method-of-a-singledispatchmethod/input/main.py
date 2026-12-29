from functools import singledispatchmethod


class Printer:
    @singledispatchmethod
    def show(self, value):
        return "something"

    @show.register
    def _(self, value: str):  # |value
        return "text"


assert Printer().show("a") == "text"
