import asyncio

seen = []


async def note(name, value):
    seen.append(name)
    await asyncio.sleep(0)
    return value


async def run(a, b):
    seen.clear()
    if await note("a", a):
        if await note("b", b):
            seen.append("body")
    return seen[:]


assert asyncio.run(run(1, 1)) == ["a", "b", "body"]
assert asyncio.run(run(1, 0)) == ["a", "b"]
assert asyncio.run(run(0, 1)) == ["a"]
