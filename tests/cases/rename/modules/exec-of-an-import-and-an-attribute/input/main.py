namespace = {}
exec("import lib", namespace)
assert namespace["lib"].helper() == 1
