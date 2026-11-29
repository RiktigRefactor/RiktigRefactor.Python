def old(argument):
    return "old"


def new(argument):
    return "new"


function = old


def replace_function():
    global function
    function = new


def call():
    return function(replace_function())  # [replace_function()]


assert call() == "old"
