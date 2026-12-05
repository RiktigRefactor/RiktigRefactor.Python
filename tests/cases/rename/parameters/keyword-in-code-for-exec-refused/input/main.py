def double(x):  # |x
    return x * 2


results = {}
exec("results['double'] = double(x=2)")
assert results == {"double": double(2)}
