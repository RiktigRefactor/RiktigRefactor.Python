import asyncio


class Order:
    async def amount(self):
        return 3

    async def label(self):
        return str(await self.amount())


assert asyncio.run(Order().label()) == "3"
