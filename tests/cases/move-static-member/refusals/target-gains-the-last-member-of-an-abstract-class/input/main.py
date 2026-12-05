import collections.abc


class T:
    def __aiter__(self):
        return self

    async def __anext__(self):
        raise StopAsyncIteration

    async def asend(self, value):
        return value

    async def athrow(self, error):
        raise error


class S:
    @staticmethod
    async def aclose():  # |aclose
        return None

    def describe(self):
        return "S"


match T():
    case collections.abc.AsyncGenerator():
        raise AssertionError("T has no method aclose")
