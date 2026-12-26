import asyncio


async def numbers(stop):
    yield 1
    if stop:
        # [
        stop = None
        return
        # ]
    yield 2


async def collect(stop):
    return [number async for number in numbers(stop)]


assert [asyncio.run(collect(True)), asyncio.run(collect(False))] == [[1], [1, 2]]
