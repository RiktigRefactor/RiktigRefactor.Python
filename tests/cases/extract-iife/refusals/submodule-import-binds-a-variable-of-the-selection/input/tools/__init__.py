import sys
# [
config = None
import tools.config
shown = type(config).__name__
# ]
print(shown)
assert shown == "module"
