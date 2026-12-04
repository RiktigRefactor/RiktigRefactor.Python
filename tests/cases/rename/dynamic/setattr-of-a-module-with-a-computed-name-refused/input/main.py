import lib

for name, value in {"limit": 5}.items():
    setattr(lib, name, value)
assert lib.get() == 5
print(lib.get())
