from lib import *


def doubled():
    global limit  # |limit
    limit = limit * 2
    return limit


assert doubled() == 20
