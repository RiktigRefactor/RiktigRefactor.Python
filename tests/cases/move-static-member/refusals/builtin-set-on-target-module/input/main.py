import a
import b
from a import S

b.len = lambda x: 99
print(S.m([1, 2]))
assert S.m([1, 2]) == 2
