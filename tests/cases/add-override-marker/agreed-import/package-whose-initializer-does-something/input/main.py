from shop.rounded import Rounded

assert Rounded().total() == 2 and repr(Rounded()) == "price"
import shop

assert shop.loaded == ["shop", "price", "rounded"]
