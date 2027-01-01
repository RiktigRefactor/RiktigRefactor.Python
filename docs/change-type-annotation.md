# Change Type Annotation

Gives a parameter, return, variable, or attribute another type, and proves that the program runs the same, within its [limitations](limitations.md#change-type-annotation).
**It makes no claim that a type is right**; run a type checker.

The cursor, `--type`, `--type-import` and `--allow-annotation-readers` are those of [Add Type Annotation](add-type-annotation.md), but a type is always needed, and there must be one already.
Only the text of the type changes, and an import that only the old type needed stays.

## Why it preserves behavior

What holds for a type that is [added](add-type-annotation.md#why-it-preserves-behavior) holds for the new one, and whatever could read it could read the old one.
Losing the old type must also not be noticed:

- Where Python evaluated it, it must be a type that would be accepted there, so evaluating it did nothing and did not fail.
- Its names, and the new type's, must be module globals, builtins, or unbound, not variables of a function or class around it, which Python would keep alive, nor `super` or `__class__`.
  `:=`, `yield` and `await` are refused.
- A variable of a class body can be a field.
  It is accepted only in an undecorated class directly in the module, with no base, metaclass, or subclass, whose body runs nothing and that is only called or used for its members, where the workspace neither lists members nor calls `dataclass`.
  `--allow-annotation-readers` accepts other classes, except dataclasses, `NamedTuple` and `TypedDict`; frameworks such as attrs and pydantic only give the warning.

The [hazards](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md) are those of [Add Type Annotation](add-type-annotation.md#hazards), and for the old type the ones above.
A comment inside the old type, and an unchanged type, are refused too.
