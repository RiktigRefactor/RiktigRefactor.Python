import sys

def greeting_for(name):
    return "Hello, " + name

if sys.version_info >= (3, 0):

    def greet(name):
        return greeting_for(name)

else:

    def greet(name):
        return name


assert greet("Ada") == "Hello, Ada"
