import lib
import settings

print(lib.size_of_the_script(), settings.__name__)
assert lib.size_of_the_script() == 3
