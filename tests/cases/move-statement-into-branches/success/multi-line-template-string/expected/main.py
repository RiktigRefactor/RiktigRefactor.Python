def f(flag):
    if flag:
        x = (
            t"""
        kept
""")
    else:
        x = (
            t"""
        kept
""")
    return x


assert f(True).strings == ("\n        kept\n",)
assert f(False).strings == ("\n        kept\n",)
