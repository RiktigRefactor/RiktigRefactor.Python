from collections.abc import AsyncGenerator


class T:
    def describe(self):
        return "T"


class Numbers:
    def __aiter__(self):
        return self

    async def __anext__(self):
        raise StopAsyncIteration

    async def asend(self, value):
        return value

    async def athrow(self, error):
        raise error

    @staticmethod
    async def aclose():  # |aclose
        return None


assert issubclass(Numbers, AsyncGenerator)
