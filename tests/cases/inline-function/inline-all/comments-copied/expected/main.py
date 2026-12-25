def score(points):
    # The names of the points.
    names = ["Love", "Fifteen", "Thirty", "Forty"]
    # Points past three are all called Forty here.
    return (names[
        min(points, 3)  # Clamped.
    ])


assert score(2) == "Thirty"
assert score(5) == "Forty"
