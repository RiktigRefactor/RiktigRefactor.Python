price = 2
total = price * 3  # [price * 3]

assert sorted(name for name in globals() if not name.startswith("_")) == ["price", "total"]
