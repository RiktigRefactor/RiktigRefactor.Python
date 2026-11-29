def greet(
    name,
):
    """Says hello."""
    greeting = "Hello"
    # The greeting comes first.
    return f"{greeting}, {name}"


assert greet("Ada") == "Hello, Ada"
