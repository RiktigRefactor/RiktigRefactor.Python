import asyncio


class Order:
    async def amount(self):
        return 3

    async def label(self):
        return str(await self.amount())


assert asyncio.new_event_loop().run_until_complete(Order().label()) == "3"
