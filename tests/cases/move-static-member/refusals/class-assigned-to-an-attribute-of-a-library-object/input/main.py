import ctypes


class T:
    OTHER = 0


class OneMore:
    OTHER = 0

    @staticmethod
    def from_param(value):  # |from_param
        return ctypes.c_long(value + 1)


to_int = ctypes.pythonapi.PyLong_FromLong
to_int.restype = ctypes.py_object
to_int.argtypes = [OneMore]
assert to_int(5) == 6
