import asyncio


async def numbers():
    if 0:  # |if
        yield 1
    await asyncio.sleep(0)


assert hasattr(numbers(), "__anext__")
