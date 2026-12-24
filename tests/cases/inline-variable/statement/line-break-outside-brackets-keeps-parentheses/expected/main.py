def total(points):
    return (points.count("a")
        + len(points))


assert total("aab") == 5
