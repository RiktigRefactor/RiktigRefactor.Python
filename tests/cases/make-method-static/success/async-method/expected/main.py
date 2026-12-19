import asyncio


class Order:
    def __init__(self, price):
        self.price = price

    @staticmethod
    async def total(order, qty):
        return order.price * qty

    async def double(self):
        return await Order.total(self, 2)


assert asyncio.run(Order(5).double()) == 10
