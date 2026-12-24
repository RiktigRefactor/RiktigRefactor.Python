from lib import *

try:
    from settings_of_the_site import *
except ImportError:
    pass

assert helper() == 1
