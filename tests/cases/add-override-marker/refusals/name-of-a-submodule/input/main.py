import shop
import shop.override

assert shop.override.RATE == 1 and str(shop.Rounded()) == "2"
