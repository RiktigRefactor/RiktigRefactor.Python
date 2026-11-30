import asyncio


async def fetch():
    return 1


assert asyncio.run(fetch()) == 1
