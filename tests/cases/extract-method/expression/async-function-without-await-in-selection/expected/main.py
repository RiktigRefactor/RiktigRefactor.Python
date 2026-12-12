import asyncio


def extracted(a, b):
    return a * b + 1

async def fetch_total(a, b):
    await asyncio.sleep(0)
    return extracted(a, b)


assert asyncio.run(fetch_total(2, 3)) == 7
