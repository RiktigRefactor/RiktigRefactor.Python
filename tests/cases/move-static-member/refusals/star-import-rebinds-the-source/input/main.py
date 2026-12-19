from middle import Source

try:
    print(Source.limit)
except AttributeError:
    print("another class")
else:
    raise AssertionError("main.py has the class of other.py")
