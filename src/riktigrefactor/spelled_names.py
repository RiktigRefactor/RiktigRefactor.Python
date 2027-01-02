"""Whether anything in the workspace, or only its code, spells a name.

A new name that nothing spells cannot be what any code means, however the code finds names: by `getattr`, `exec`,
`globals()`, `sys.modules`, a star import, or the path of a string. Code that computes a name, or goes through all the
names of a module, is a limitation (see docs/limitations.md).

A function that no code spells is not used, whatever comments and docstrings say about it.
"""

from __future__ import annotations

import ast
import unicodedata

from riktigrefactor.name_locations import words_in_text
from riktigrefactor.workspace import SourceFile, Workspace

_CACHE_KEY = "every-spelled-word"


def is_spelled_nowhere(workspace: Workspace, name: str) -> bool:
    """No file that the tool reads has the name as a word: in code, a comment, a string, or a string without its escapes."""
    words = workspace.analysis_cache.get(_CACHE_KEY)
    if words is None:
        words = _every_word(workspace)
        workspace.analysis_cache[_CACHE_KEY] = words
    return unicodedata.normalize("NFKC", name) not in words


def words_of_code(workspace: Workspace) -> frozenset[str]:
    """Every name and word that the code of the workspace can use, also that of scripts without a suffix."""
    key = "words-of-code"
    words: frozenset[str] | None = workspace.analysis_cache.get(key)
    if words is None:
        words = frozenset().union(
            *(words_of_code_in(workspace, file) for file in workspace.files.values()),
            *map(words_in_text, workspace.scripts.values()),
        )
        workspace.analysis_cache[key] = words
    return words


def words_of_code_in(workspace: Workspace, file: SourceFile) -> frozenset[str]:
    """The identifiers of the file, and the words of its strings, which `getattr` or `exec` may get. Comments do not
    count, nor do strings that are whole statements, such as docstrings, unless they hold examples that doctest may run.
    """
    key = ("words-of-code-in", file.path)
    words: frozenset[str] | None = workspace.analysis_cache.get(key)
    if words is None:
        words = frozenset(_words_in_tree(file.tree))
        workspace.analysis_cache[key] = words
    return words


def _words_in_tree(tree: ast.Module) -> set[str]:
    words: set[str] = set()
    whole_statements = {
        id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (str, bytes)):
                text = _text_of(node.value)
                if id(node) not in whole_statements or ">>>" in text:
                    words |= words_in_text(text)
            continue
        for _, field in ast.iter_fields(node):
            for value in field if isinstance(field, list) else [field]:
                if isinstance(value, str):
                    words.update(value.split("."))
    return words


def _text_of(value: str | bytes) -> str:
    return value.decode("latin-1") if isinstance(value, bytes) else value


def _every_word(workspace: Workspace) -> set[str]:
    words: set[str] = set()
    for file in workspace.files.values():
        words |= words_in_text(file.text)
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
                value = _text_of(node.value)
                if value not in words:
                    words |= words_in_text(value)
    for text in workspace.scripts.values():
        words |= words_in_text(text)
    for other in (*workspace.build_files, *workspace.stub_files):
        words |= words_in_text(other.text)
    return words
