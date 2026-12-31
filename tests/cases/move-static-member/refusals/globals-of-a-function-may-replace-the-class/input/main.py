import a

assert a.h() == 5
a.h.__globals__["Source"] = a.Fake
assert a.h() == "fake"
