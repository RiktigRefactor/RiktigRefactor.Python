import abc
import enum
from typing import NamedTuple

scale = 10  # |scale


class Level(enum.IntEnum):
    LOW = scale
    HIGH = scale * 2


class Reader(abc.ABC):
    limit = scale

    @abc.abstractmethod
    def read(self, size=scale): ...


class Point(NamedTuple):
    x: int = scale


class Plain(Reader, metaclass=abc.ABCMeta):
    step = scale

    def read(self, size=scale):
        return size


assert (Level.HIGH, Reader.limit, Point().x, Plain.step, Plain().read()) == (20, 10, 10, 10, 10)
print(Level.HIGH.value)
