def greeting(name):
    return "Hello, " + name

def greet(name):
    return greeting(name)


assert greet("Ada") == "Hello, Ada"
