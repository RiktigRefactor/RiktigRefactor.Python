import asyncio


class Order:
    async def total(self):  # |total
        return 3

    async def label(self):
        return str(await self.total())


assert asyncio.run(Order().label()) == "3"
