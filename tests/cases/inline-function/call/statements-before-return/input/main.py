def describe(points, name):
    """Describe the score."""
    # The names of the points.
    names = ["Love", "Fifteen", "Thirty", "Forty"]
    label = names[points]
    return f"{name}: {label}"


def score(points, name):
    return describe(points, name)  # |describe


assert score(2, "Ann") == "Ann: Thirty"
