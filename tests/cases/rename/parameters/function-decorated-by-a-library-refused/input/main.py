import atexit


@atexit.register
def goodbye(status=0):  # |status
    return status


assert goodbye() == 0
