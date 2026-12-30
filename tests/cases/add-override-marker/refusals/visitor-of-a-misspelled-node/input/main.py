import ast


class Names(ast.NodeVisitor):
    def visit_Nmae(self, node):  # |visit_Nmae
        pass



def check_marked_methods_override(cls):
    for name, member in vars(cls).items():
        if getattr(member, "__dict__", None):
            assert any(name in vars(base) for base in cls.__mro__[1:]), name

check_marked_methods_override(Names)
