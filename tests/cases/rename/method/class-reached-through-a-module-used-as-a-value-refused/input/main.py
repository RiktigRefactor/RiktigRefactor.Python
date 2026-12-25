import os
import shop

system = os
Kind = system.sys.modules["shop"].Order

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
