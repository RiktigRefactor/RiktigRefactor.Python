import inspect
import io

freed = []


def _note_freed(self):
    freed.append(type(self).__name__)


def with_finalizer(cls):
    setattr(cls, "__del__", _note_freed)
    return cls


class Aliased:
    __del__ = _note_freed


class Patched:
    pass


Patched.__del__ = _note_freed


@with_finalizer
class Decorated:
    pass


class Base:
    pass


class Derived(Base):
    pass


Base.__del__ = _note_freed


class Closing(io.StringIO):
    def close(self):
        freed.append("Closing")
        super().close()


def rebind_each():
    item = Aliased()
    item = Patched()
    item = Decorated()
    item = Derived()
    item = Closing()
    item = 0
    freed.append("after")
    return item


def captured(limit):
    total = limit * 2

    def inner():
        return total

    return sorted(inspect.getclosurevars(inner).nonlocals)


print(rebind_each(), freed)
print(captured(3))
