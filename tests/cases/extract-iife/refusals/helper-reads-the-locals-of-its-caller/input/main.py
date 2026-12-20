import sys


def fill_in(template):
    return template.format_map(sys._getframe(1).f_locals)


def greeting(name):
    return fill_in("Hello, {name}")  # [fill_in("Hello, {name}")]


print(greeting("Ada"))
assert greeting("Ada") == "Hello, Ada"
