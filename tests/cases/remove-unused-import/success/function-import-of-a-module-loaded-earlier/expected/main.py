import registry
import plugin


def count():
    return len(registry.names)


assert count() == 1
