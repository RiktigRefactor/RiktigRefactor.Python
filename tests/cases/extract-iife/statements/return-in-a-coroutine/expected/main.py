import asyncio


async def total(price, quantity):
    await asyncio.sleep(0)
    def _extracted1(quantity, price):
        if quantity == 0:
            return 0
        return price * quantity
    return _extracted1(quantity, price)


assert asyncio.run(total(2, 3)) == 6
assert asyncio.run(total(2, 0)) == 0
