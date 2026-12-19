import cProfile
import contextlib
import io


class Order:
    def __init__(self):
        self.total = 4  # |total


order = Order()
with contextlib.redirect_stdout(io.StringIO()) as output:
    cProfile.run("print(order.total * 1111)")
assert "4444" in output.getvalue()
