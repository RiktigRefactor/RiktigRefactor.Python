# Convert to instance method

Turns a module-level function into a method of the class whose `self` every call passes as its first argument.
The function moves, with the comment lines right above it, to the end of the class body, and each call `f(self, a)` becomes `self.f(a)`.
It is the inverse of [Move to module level](move-to-module-level.md), and follows the specification's [Convert static method to instance method](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/convert-to-instance-method.md).

## Before

```python
def tie_score(game):
    return game.points


class Game:
    def score(self):
        return tie_score(self)
```

## After

```python
class Game:
    def score(self):
        return self.tie_score()

    def tie_score(game):
        return game.points
```

The receiver keeps its name; use Rename to change it to `self`.
To turn a nested function inside a method into a method, run Move to module level on it first, then this.

## The option

- `receiver` (required): the name of the parameter that becomes the receiver; it must be the first positional parameter, without a default.
- `allowOpenClass`: convert even if the class is used other than by calling it, with a warning (`open-class`) at each such use.
  Then the tool cannot prove that the methods receive only instances of the class (a subclass elsewhere, or `Class.method(other)`), so the result can change behavior.

## Why each call keeps its behavior

`self.f(a)` does what `f(self, a)` did only if looking up `f` on `self` finds the new method, so the tool proves that every receiver is an instance of the class itself:

- every receiver argument is `self`, the first parameter, only ever read, of an undecorated method of the class; not `__new__`, `__init_subclass__` or `__class_getitem__`, which receive the class; and the method is not used as a value in the class body (as in `staticmethod(method)`);
- the class is defined once at module level, with no base, keyword, decorator, or `__getattribute__`, and is used only by calling it (unless `allowOpenClass`);
- no code in the workspace uses `type`, `dir`, `vars`, `eval`, `exec`, `compile`, `.__class__`, `.__func__`, `.__dict__`, attribute hooks such as `object.__getattribute__`, or `getattr` and its relatives with a name that is not a literal, which could reach a class or a method's function from an object, or change an object's attributes by spelling.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on a function defined once with `def` at the top level of the file (`not-a-module-function`); `async def` is not supported.
- The receiver is not the first positional parameter, or has a default (`receiver-not-first-parameter`).
- The definition would behave differently in a class body: a decorator, annotation, type parameter, non-constant default, private name (`__x`, which the class mangles), `super`, or `__class__` (`definition-changes-in-class`).
- A use of the function is not a call in the same file that passes `self` of a method of one class as its first positional argument; or it unpacks `*` or `**`; or it would raise `TypeError` on binding its arguments (the message names the function); or it is inside an f-string or template string; or it has a comment or parentheses around the receiver (`call-not-convertible`).
  The function must be called at least once, since the calls name the class.
- The function is defined after the class, so a method could run before the function exists (`function-defined-after-class`).
- The class is not closed, as above (`class-not-closed`).
- The name is a dunder name, a class body binds it, any attribute with the name is used, or a class pattern matches it (`method-name-taken`).
- Code may use the name by its spelling, or reach a class or a method's function by reflection (`dynamic-access-possible`).

The method's `__qualname__` becomes `Class.f`, the module loses the attribute `f`, and the class gains it.
A recursive function, whose own calls pass its receiver parameter rather than `self`, is refused.

## Command

```shell
riktig-py convert-to-instance-method --experimental --workspace . --file src/tennis.py --at 1:5 --selection-pattern 'def (tie_score)' --receiver game
```
