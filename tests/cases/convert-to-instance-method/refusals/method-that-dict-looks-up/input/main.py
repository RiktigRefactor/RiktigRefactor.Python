def keys(settings):  # |keys
    return ["a"]


class Settings:
    def __iter__(self):
        return iter([("a", 1), ("b", 2)])

    def __getitem__(self, name):
        return 0

    def names(self):
        return keys(self)


settings = Settings()
assert settings.names() == ["a"]
assert dict(settings) == {"a": 1, "b": 2}
