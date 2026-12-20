try:
    import lib
except ImportError:
    lib = None

print(lib.describe())
