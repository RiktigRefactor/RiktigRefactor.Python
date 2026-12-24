import asyncio


async def subtract(a, b):  # |subtract
    return a - b


async def main():
    return await subtract(await subtract(9, 1), 2)


loop = asyncio.new_event_loop()
assert loop.run_until_complete(main()) == 6
loop.close()
