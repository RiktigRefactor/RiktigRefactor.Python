class T:
    'T'


def hide():
    global len
    len = lambda x: 99


hide()
