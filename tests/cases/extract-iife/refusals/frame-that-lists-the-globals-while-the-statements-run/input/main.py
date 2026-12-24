import peeking

# [
net = 5
seen = peeking.peek()
# ]
assert len([name for name in seen if len(name) == 3]) == 1
