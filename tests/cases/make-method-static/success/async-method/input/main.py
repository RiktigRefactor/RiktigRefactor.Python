import asyncio


class Order:
    def __init__(self, price):
        self.price = price

    async def total(self, qty):  # |total
        return self.price * qty

    async def double(self):
        return await self.total(2)


assert asyncio.run(Order(5).double()) == 10
