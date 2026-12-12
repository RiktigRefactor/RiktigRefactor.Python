import sys

if sys.version_info >= (3, 0):

    def greet(name):
        return "Hello, " + name  # ["Hello, " + name]

else:

    def greet(name):
        return name


assert greet("Ada") == "Hello, Ada"
