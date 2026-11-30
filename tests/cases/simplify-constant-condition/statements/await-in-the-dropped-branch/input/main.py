import asyncio


async def fetch():
    if 0:  # |if
        await asyncio.sleep(1)
    return 1


assert asyncio.run(fetch()) == 1
