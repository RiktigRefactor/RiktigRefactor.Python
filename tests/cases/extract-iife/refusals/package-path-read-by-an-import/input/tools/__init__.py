import os
# [
__path__ = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "parts")]
from .sizes import SIZE
# ]
print(SIZE)
assert SIZE == 3
