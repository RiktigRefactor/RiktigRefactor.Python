"""Makes a copy of the tool that Python 3.5 and 3.6 can run.

The code is written for later versions: Python 3.6 has no postponed annotations and no dataclasses, and Python 3.5 has no
f-strings, no annotations of variables, and dictionaries without an order. The copy has the same code without these.

Usage: python npm/older_python.py                      writes older-python/, which is in the npm package
       python npm/older_python.py --with-tests <dir>   writes the whole repository, to run the tests in it

It needs Python 3.9 or later.
"""

from __future__ import annotations

import ast
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "riktigrefactor"
SUPPORT = Path(__file__).with_name("older_python_support.py")
CODE_OF_TESTS = (ROOT / "tests", ROOT / "tests" / "corpus")
_SUPPORT_NAME = "_older"
_IMPORT_OF_SUPPORT = ast.parse(
    f"from riktigrefactor import older_python as {_SUPPORT_NAME}"
).body[0]
_NODE_CLASSES = {"AnnAssign", "Constant", "FormattedValue", "JoinedStr"}
_FROM_DATACLASSES = {"dataclass", "field", "replace"}


def _support(name: str) -> ast.Attribute:
    return ast.Attribute(ast.Name(_SUPPORT_NAME, ast.Load()), name, ast.Load())


def _call(name: str, *arguments: ast.expr) -> ast.Call:
    return ast.Call(_support(name), list(arguments), [])


class _Older(ast.NodeTransformer):
    def visit_ImportFrom(self, node: ast.ImportFrom) -> ast.AST | None:
        if node.module == "__future__":
            return None
        if node.module == "dataclasses":
            unknown = {alias.name for alias in node.names} - _FROM_DATACLASSES
            if unknown:
                raise ValueError(f"no replacement for {unknown} of dataclasses")
            node.module = "riktigrefactor.older_python"
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        self.generic_visit(node)
        node.returns = None
        node.body = node.body or [ast.Pass()]
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_arg(self, node: ast.arg) -> ast.AST:
        node.annotation = None
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AST | None:
        if node.value is None:
            return None
        return self.visit(ast.Assign([node.target], node.value))

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        is_dataclass = any("dataclass" in ast.unparse(d) for d in node.decorator_list)
        names = [
            statement.target.id
            for statement in node.body
            if isinstance(statement, ast.AnnAssign)
            and "ClassVar" not in ast.unparse(statement.annotation)
        ]
        self.generic_visit(node)
        if is_dataclass:
            fields = ast.Tuple([ast.Constant(name) for name in names], ast.Load())
            target = ast.Name("_names_of_fields", ast.Store())
            node.body.append(ast.Assign([target], fields))
        node.body = node.body or [ast.Pass()]
        return node

    def generic_visit(self, node: ast.AST) -> ast.AST:
        super().generic_visit(node)
        if isinstance(node, (ast.If, ast.For, ast.While, ast.With)) and not node.body:
            node.body = [ast.Pass()]
        return node

    def visit_JoinedStr(self, node: ast.JoinedStr) -> ast.AST:
        arguments: list[ast.expr] = []
        template = self._template(node, arguments)
        format_method = ast.Attribute(ast.Constant(template), "format", ast.Load())
        return ast.Call(format_method, arguments, [])

    def _template(self, node: ast.JoinedStr, arguments: list[ast.expr]) -> str:
        template = ""
        for part in node.values:
            if isinstance(part, ast.Constant):
                template += part.value.replace("{", "{{").replace("}", "}}")
                continue
            arguments.append(self.visit(part.value))
            conversion = "" if part.conversion == -1 else f"!{chr(part.conversion)}"
            spec = ""
            if part.format_spec is not None:
                spec = f":{self._template(part.format_spec, arguments)}"
            template += f"{{{conversion}{spec}}}"
        return template

    def visit_Dict(self, node: ast.Dict) -> ast.AST:
        self.generic_visit(node)
        items = [
            ast.Starred(
                ast.Call(ast.Attribute(value, "items", ast.Load()), [], []), ast.Load()
            )
            if key is None
            else ast.Tuple([key, value], ast.Load())
            for key, value in zip(node.keys, node.values)
        ]
        return _call("ordered_dict", *([ast.List(items, ast.Load())] if items else []))

    def visit_DictComp(self, node: ast.DictComp) -> ast.AST:
        self.generic_visit(node)
        item = ast.Tuple([node.key, node.value], ast.Load())
        return _call("ordered_dict", ast.GeneratorExp(item, node.generators))

    def visit_keyword(self, node: ast.keyword) -> ast.AST:
        self.generic_visit(node)
        if node.arg == "default_factory" and ast.unparse(node.value) == "dict":
            node.value = _support("ordered_dict")
        return node

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        called = ast.unparse(node.func)
        if called == "dict":
            node.func = _support("ordered_dict")
        elif called in ("defaultdict", "collections.defaultdict"):
            node.func = _support("ordered_defaultdict")
        elif called == "dict.fromkeys":
            node.func = ast.Attribute(_support("ordered_dict"), "fromkeys", ast.Load())
        elif called == "json.loads":
            node.func = _support("loads")
        elif called.endswith(".resolve") and not node.args:
            return _call("resolved", node.func.value)
        elif called == "ast.get_docstring":
            node.func = _support("get_docstring")
        elif called == "subprocess.run":
            node.func = _support("run")
        elif called.endswith(".isascii") and not node.args:
            return _call("is_ascii", node.func.value)
        return node

    def visit_Name(self, node: ast.Name) -> ast.AST:
        return ast.Constant(value=False) if node.id == "TYPE_CHECKING" else node

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        self.generic_visit(node)
        is_of_ast = isinstance(node.value, ast.Name) and node.value.id == "ast"
        return _support(node.attr) if is_of_ast and node.attr in _NODE_CLASSES else node


def _drop_unused_imports_of_typing(tree: ast.Module) -> None:
    """Only annotations used them, and the first releases of Python 3.5 do not have them all."""
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    for node in list(tree.body):
        if isinstance(node, ast.ImportFrom) and node.module == "typing":
            node.names = [a for a in node.names if (a.asname or a.name) in used]
            if not node.names:
                tree.body.remove(node)


def older(text: str) -> str:
    tree = _Older().visit(ast.parse(text))
    _drop_unused_imports_of_typing(tree)
    if _SUPPORT_NAME in {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}:
        at = 1 if ast.get_docstring(tree) is not None else 0
        tree.body.insert(at, _IMPORT_OF_SUPPORT)
    return ast.unparse(ast.fix_missing_locations(tree)) + "\n"


def support_module() -> str:
    """The module that the copy imports, without what a formatter writes and Python 3.5 rejects: `def f(**others,)`."""
    return ast.unparse(ast.parse(SUPPORT.read_text(encoding="utf-8"))) + "\n"


def write_package(target: Path) -> None:
    target.mkdir(parents=True)
    for source in PACKAGE.glob("*.py"):
        text = older(source.read_text(encoding="utf-8"))
        (target / source.name).write_text(text, encoding="utf-8", newline="\n")
    (target / "older_python.py").write_text(
        support_module(), encoding="utf-8", newline="\n"
    )
    shutil.copy(PACKAGE / "SKILL.md", target)


def write_repository(target: Path) -> None:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode()
    for name in filter(None, listed.split("\0")):
        source = ROOT / name
        if not source.is_file() or source.is_relative_to(PACKAGE):
            continue
        copy = target / name
        copy.parent.mkdir(parents=True, exist_ok=True)
        if source.parent in CODE_OF_TESTS and source.suffix == ".py":
            text = older(source.read_text(encoding="utf-8"))
            copy.write_text(text, encoding="utf-8", newline="\n")
        elif source == SUPPORT:
            copy.write_text(support_module(), encoding="utf-8", newline="\n")
        else:
            shutil.copy(source, copy)
    write_package(target / "src" / "riktigrefactor")
    shutil.copytree(
        target / "src" / "riktigrefactor", target / "older-python" / "riktigrefactor"
    )


def main(arguments: list[str]) -> None:
    if arguments[:1] == ["--with-tests"] and len(arguments) == 2:
        write_repository(Path(arguments[1]).resolve())
    elif arguments:
        sys.exit(__doc__)
    else:
        target = ROOT / "older-python"
        if target.exists():
            shutil.rmtree(target)
        write_package(target / "riktigrefactor")


if __name__ == "__main__":
    main(sys.argv[1:])
