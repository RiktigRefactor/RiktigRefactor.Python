class Prices:
    total = 2 * 3  # [2 * 3]


assert [name for name in vars(Prices) if not name.startswith("_")] == ["total"]
