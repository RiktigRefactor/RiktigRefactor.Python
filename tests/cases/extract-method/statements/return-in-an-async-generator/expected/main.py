import asyncio

log = []


def extracted(stop):
    if stop:
        return
    log.append("ended")

async def numbers(stop):
    yield 1
    extracted(stop)


async def collect(stop):
    return [number async for number in numbers(stop)]


assert asyncio.run(collect(True)) == [1]
assert log == []
assert asyncio.run(collect(False)) == [1]
assert log == ["ended"]
