import asyncio


async def subtract(b, a):
    return a - b


async def main():
    return await subtract(2, await subtract(1, 9))


loop = asyncio.new_event_loop()
assert loop.run_until_complete(main()) == 6
loop.close()
