"""Whether anything in the workspace spells a name.

A new name that nothing spells cannot be what any code means, however the code finds names: by `getattr`, `exec`,
`globals()`, `sys.modules`, a star import, or the path of a string. Code that computes a name, or goes through all the
names of a module, is a limitation (see docs/limitations.md).
"""

from __future__ import annotations

import ast
import unicodedata

from riktigrefactor.name_locations import words_in_text
from riktigrefactor.workspace import Workspace

_CACHE_KEY = "every-spelled-word"


def is_spelled_nowhere(workspace: Workspace, name: str) -> bool:
    """No file that the tool reads has the name as a word: in code, a comment, a string, or a string without its escapes."""
    words = workspace.analysis_cache.get(_CACHE_KEY)
    if words is None:
        words = _every_word(workspace)
        workspace.analysis_cache[_CACHE_KEY] = words
    return unicodedata.normalize("NFKC", name) not in words


def _every_word(workspace: Workspace) -> set[str]:
    words: set[str] = set()
    for file in workspace.files.values():
        words |= words_in_text(file.text)
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
                value = node.value
                if isinstance(value, bytes):
                    value = value.decode("latin-1")
                if value not in words:
                    words |= words_in_text(value)
    for text in workspace.scripts.values():
        words |= words_in_text(text)
    for other in (*workspace.build_files, *workspace.stub_files):
        words |= words_in_text(other.text)
    return words
