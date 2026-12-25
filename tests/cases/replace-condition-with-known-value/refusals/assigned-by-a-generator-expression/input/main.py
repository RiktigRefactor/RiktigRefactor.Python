def f(x):
    later = ((x := value) for value in (1, 2))
    if x is None:
        next(later)
        return x is None  # [x is None]
    return None


assert f(None) is False
