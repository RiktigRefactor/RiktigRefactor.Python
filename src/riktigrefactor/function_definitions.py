"""What Python evaluates when a function is defined, so where the function is defined matters."""

from __future__ import annotations

import ast


def has_decorator_or_annotation(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
) -> bool:
    """Whether it has a decorator, type parameter, or annotation."""
    arguments = function.args
    every_parameter = [
        *arguments.posonlyargs,
        *arguments.args,
        *arguments.kwonlyargs,
        arguments.vararg,
        arguments.kwarg,
    ]
    return bool(
        function.decorator_list
        or getattr(function, "type_params", None)
        or function.returns is not None
        or any(
            parameter is not None and parameter.annotation is not None
            for parameter in every_parameter
        )
    )


def has_only_constant_defaults(arguments: ast.arguments) -> bool:
    defaults = [
        *arguments.defaults,
        *(default for default in arguments.kw_defaults if default is not None),
    ]
    return all(isinstance(default, ast.Constant) for default in defaults)
