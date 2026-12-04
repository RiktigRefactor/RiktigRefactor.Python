try:
    qq  # |qq
except NameError:
    qq = 'fallback'
print(qq)
assert qq == 'fallback'
