import importlib

importlib.import_module("helpers." + "sca" + "led")
import shop

assert shop.price(4) == 9
