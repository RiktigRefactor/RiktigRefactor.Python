from lib import work

namespace = getattr(work, "__globals__")
assert namespace["work"](2, 3) == 7
