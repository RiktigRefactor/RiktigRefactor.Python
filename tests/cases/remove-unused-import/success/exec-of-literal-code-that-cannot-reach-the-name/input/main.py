from json import dumps  # |dumps

namespace = {}
exec("total = 1 + 2", namespace)
assert namespace["total"] == 3
