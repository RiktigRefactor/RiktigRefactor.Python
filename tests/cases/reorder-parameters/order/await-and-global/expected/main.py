import asyncio

count = 0


def join(b, a):
    return a, b


async def add():
    global count
    count += 1
    return count


async def call(parameter):
    return join(a=await add(), b=count), join(parameter, await add())


loop = asyncio.new_event_loop()
assert loop.run_until_complete(call(0)) == ((1, 1), (2, 0))
loop.close()
