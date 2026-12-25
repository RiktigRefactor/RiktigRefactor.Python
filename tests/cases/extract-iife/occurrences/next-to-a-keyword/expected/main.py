def label(a):
    total = lambda a: 'x'+ a
    first =total(a)
    a = "c"
    return total(a), first


assert label("b") == ("xc", "xb")
