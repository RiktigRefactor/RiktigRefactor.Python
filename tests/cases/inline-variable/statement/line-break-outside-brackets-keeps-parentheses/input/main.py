def total(points):
    result = (  # |result
        points.count("a")
        + len(points)
    )
    return result


assert total("aab") == 5
