"""Foo is the class."""
import logging

__all__ = ["Bar"]

log = logging.getLogger(__name__)


class Bar:
    """A Foo."""


def check(name):
    if name == "Foo":
        print("Foo found", f"{name} is Foo")
    log.info("made %s", "Foo")
    assert name, "Foo needs a name"
    if not name:
        raise ValueError("Foo " + name)
    return Bar()


assert isinstance(check("Fo" + "o"), Bar)
assert __doc__ == "Foo is the class."
assert Bar.__doc__ == "A Foo."
