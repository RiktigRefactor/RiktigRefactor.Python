class Node:  # |Node
    tag = "n"


class Tree:
    root: Node


Tree.late = 5
assert Tree.__annotations__["root"].tag == "n"
