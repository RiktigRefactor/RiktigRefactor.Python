import registry


def load():
    import plugin  # |plugin
    return registry.names


assert load() == ["loaded"]
