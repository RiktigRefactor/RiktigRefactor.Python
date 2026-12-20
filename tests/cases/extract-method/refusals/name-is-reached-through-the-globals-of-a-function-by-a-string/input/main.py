from lib import work

namespace = getattr(work, "__globals__")
namespace["extracted"] = lambda *arguments: "patched"
assert work(2, 3) == 7
