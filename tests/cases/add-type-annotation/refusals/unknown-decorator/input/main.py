COMMANDS = {}


def command(function):
    COMMANDS[function.__name__] = function
    return function


@command
def run(count):  # |count
    return count


assert COMMANDS["run"](1) == 1
