import asyncio

count = 0


def join(a, b):  # |join
    return a, b


async def add():
    global count
    count += 1
    return count


async def call(parameter):
    return join(await add(), count), join(await add(), parameter)


loop = asyncio.new_event_loop()
assert loop.run_until_complete(call(0)) == ((1, 1), (2, 0))
loop.close()
