def f(flag):
    if flag:
        pass
    else:
        pass
    x = (  # |x
        t"""
        kept
""")
    return x


assert f(True).strings == ("\n        kept\n",)
assert f(False).strings == ("\n        kept\n",)
