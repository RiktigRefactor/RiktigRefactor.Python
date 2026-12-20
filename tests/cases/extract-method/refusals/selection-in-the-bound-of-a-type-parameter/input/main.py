def make_clamp():
    def clamp[T: (int, float)](value: T) -> T:  # [(int, float)]
        return value

    return clamp


assert make_clamp()(3) == 3
