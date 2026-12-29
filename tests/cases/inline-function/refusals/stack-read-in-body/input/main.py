import traceback


def name_of_this_function():
    return traceback.extract_stack()[-1].name


def run():
    return name_of_this_function()  # |name_of_this_function


assert run() == "name_of_this_function"
