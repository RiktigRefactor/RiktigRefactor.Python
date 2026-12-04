import abc
import enum
from typing import NamedTuple

factor = 10


class Level(enum.IntEnum):
    LOW = factor
    HIGH = factor * 2


class Reader(abc.ABC):
    limit = factor

    @abc.abstractmethod
    def read(self, size=factor): ...


class Point(NamedTuple):
    x: int = factor


class Plain(Reader, metaclass=abc.ABCMeta):
    step = factor

    def read(self, size=factor):
        return size


assert (Level.HIGH, Reader.limit, Point().x, Plain.step, Plain().read()) == (20, 10, 10, 10, 10)
print(Level.HIGH.value)
