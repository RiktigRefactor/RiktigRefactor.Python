import enum
import pickle

Color = enum.Enum("Color", "RED GREEN")  # |Color

assert pickle.loads(pickle.dumps(Color.RED)) is Color.RED
