import ast
from _override import override


class Names(ast.NodeVisitor):
    def __init__(self):
        self.found = []

    @override
    def visit_Name(self, node):
        self.found.append(node.id)
        self.visit_Nmae(node)

    def visit_Nmae(self, node):
        pass

    def visit_expr(self, node):
        raise AssertionError("no node is only an expr")

    @override
    def generic_visit(self, node):
        super().generic_visit(node)


names = Names()
names.visit(ast.parse("a + b"))
assert names.found == ["a", "b"]
