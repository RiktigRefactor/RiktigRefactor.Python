import shop
import use
from shop.extra import *

assert fresh() == other() == shop.fresh() == use.fresh() == 1
