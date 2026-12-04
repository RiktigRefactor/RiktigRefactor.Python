def get():
    try:
        return qq  # |qq
    except NameError:
        return 'unset'


def set_it():
    global qq
    qq = 1
