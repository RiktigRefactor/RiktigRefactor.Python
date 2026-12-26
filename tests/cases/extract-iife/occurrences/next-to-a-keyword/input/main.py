def label(a):
    first ='x'+ a
    a = "c"
    return'x'+ a, first  # ['x'+ a]


assert label("b") == ("xc", "xb")
