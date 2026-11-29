def old(argument):
    return "old"


def new(argument):
    return "new"


function = old


def replace_function():
    global function
    function = new


def call():
    value = replace_function()  # |value
    return function(value)


assert call() == "new"
