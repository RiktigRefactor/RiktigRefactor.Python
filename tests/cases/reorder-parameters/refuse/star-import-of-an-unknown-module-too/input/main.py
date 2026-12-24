from arithmetic import *

try:
    from settings_of_the_site import *
except ImportError:
    pass

assert subtract(5, 3) == 2
