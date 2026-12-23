import asyncio

log = []


async def numbers(stop):
    yield 1
    # [
    if stop:
        log.append("stopped")
        return
    log.append("ended")
    # ]


async def collect(stop):
    return [number async for number in numbers(stop)]


assert asyncio.run(collect(True)) == [1]
assert asyncio.run(collect(False)) == [1]
assert log == ["stopped", "ended"]
