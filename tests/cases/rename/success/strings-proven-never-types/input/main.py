"""Foo is the class."""
import logging

__all__ = ["Foo"]

log = logging.getLogger(__name__)


class Foo:  # |Foo
    """A Foo."""


def check(name):
    if name == "Foo":
        print("Foo found", f"{name} is Foo")
    log.info("made %s", "Foo")
    assert name, "Foo needs a name"
    if not name:
        raise ValueError("Foo " + name)
    return Foo()


assert isinstance(check("Fo" + "o"), Foo)
assert __doc__ == "Foo is the class."
assert Foo.__doc__ == "A Foo."
