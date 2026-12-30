import asyncio
from _override import override


class Price:
    @classmethod
    def free(cls):
        return 0

    @staticmethod
    def currency():
        return "SEK"

    async def total(self):
        return 1


class Rounded(Price):  # |Rounded
    @classmethod
    def free(cls):
        return cls.__name__

    @staticmethod
    def currency():
        return "NOK"

    async def total(self):
        return 2


assert (Rounded.free(), Rounded.currency()) == ("Rounded", "NOK")
loop = asyncio.new_event_loop()
assert loop.run_until_complete(Rounded().total()) == 2
loop.close()
