import registry
import plugin


def count():
    import plugin as again  # |again
    return len(registry.names)


assert count() == 1
