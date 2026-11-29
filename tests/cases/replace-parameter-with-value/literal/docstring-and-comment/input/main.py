def greet(
    name,
    greeting,  # |greeting
):
    """Says hello."""
    # The greeting comes first.
    return f"{greeting}, {name}"


assert greet("Ada", "Hello") == "Hello, Ada"
