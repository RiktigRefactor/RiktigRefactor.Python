namespace = {}
exec("import lib\nresult = lib.double(2)", namespace)
assert namespace["result"] == 4
