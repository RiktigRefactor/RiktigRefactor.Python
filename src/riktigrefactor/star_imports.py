"""Where `from m import *` takes a global of a module of the workspace.

The binding model gives each name of the importing module that a star import may bind the global that it can be (see
name_meanings.py), so uses of the global there are found as others are. The importing module also has the global under
its name for code that finds it by its spelling, such as `globals()["f"]` there, or the path `"importer.f"`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from riktigrefactor.semantics import Symbol, SymbolKind

if TYPE_CHECKING:
    from riktigrefactor.semantics import DynamicNameUse, WorkspaceBindings


def modules_that_star_imports_mean(bindings: WorkspaceBindings) -> set[str]:
    return {
        module
        for use in bindings.dynamic_name_uses()
        if use.kind == "star-import"
        for module in bindings.modules_of_star_import(use)
    }


def is_of_one_module_of_the_workspace(
    bindings: WorkspaceBindings, use: DynamicNameUse
) -> bool:
    """Whether the star import certainly means a module that the binding model knows."""
    modules = bindings.modules_of_star_import(use)
    return len(modules) == 1 and all(
        module in bindings.workspace.modules for module in modules
    )


def globals_given_by_star_imports(
    bindings: WorkspaceBindings, symbol: Symbol
) -> list[Symbol]:
    """The same name in each module that has a star import of the module, directly or through others."""
    if not symbol.is_module_global:
        return []
    stars = [
        (bindings.workspace.files[use.file].module_key, module)
        for use in bindings.dynamic_name_uses()
        if use.kind == "star-import"
        for module in bindings.modules_of_star_import(use)
    ]
    reached = {symbol.module}
    while True:
        added = {importer for importer, module in stars if module in reached} - reached
        if not added:
            break
        reached |= added
    return [
        Symbol(SymbolKind.BINDING, module, (), symbol.name)
        for module in sorted(reached - {symbol.module})
    ]
