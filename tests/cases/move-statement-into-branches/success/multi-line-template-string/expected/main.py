def f(flag):
    if flag:
        pass
        x = (
            t"""
        kept
""")
    else:
        pass
        x = (
            t"""
        kept
""")
    return x


assert f(True).strings == ("\n        kept\n",)
assert f(False).strings == ("\n        kept\n",)
