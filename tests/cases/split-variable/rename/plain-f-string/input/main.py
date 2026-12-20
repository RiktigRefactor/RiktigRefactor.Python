def greet():
    name = "a"
    name = "b"  # |name
    return f"{name}!"


assert greet() == "b!"
