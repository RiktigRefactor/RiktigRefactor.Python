# Make Method Static

Turns an undecorated method of a closed class into a `@staticmethod` that takes its receiver as an ordinary first parameter.
The receiver is renamed, and each call `self.m(args)` becomes `Class.m(self, args)`.
It is the inverse of [Convert to Instance Method](convert-to-instance-method.md), and follows the specification's [Make Method Static](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/make-method-static.md).
Follow it with [Move to Module](move-to-module.md) or Move to Module Level to take the function out of the class.

## Before

```python
class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty):
        return self.price * qty

    def double(self):
        return self.total(2)
```

## After

```python
class Order:
    def __init__(self, price):
        self.price = price

    @staticmethod
    def total(order, qty):
        return order.price * qty

    def double(self):
        return Order.total(self, 2)
```

The cursor is on the `def`, or on a `self.method` call of the method.

## The options

- `receiverName`: the name of the new receiver parameter.
  The default is the class name in snake_case (`order` for `Order`, `line_item` for `LineItem`).
- `pass`: only `"receiver"` (the default) is accepted, because Python has no members that cannot change.

## Why each call keeps its behavior

`Class.m(self, args)` does what `self.m(args)` did only if `self` is an instance of exactly that class, so the tool proves that:

- every use of the method name is a call `self.m(...)` in the file, where `self` is the first parameter, never rebound, of an undecorated method of the class, and the arguments bind without error and are not unpacked;
- the class is closed, as for [Convert to Instance Method](convert-to-instance-method.md): defined once at module level with no base, keyword, or decorator, and used only by calling it, so no subclass can override the method; and no code may reach it without its name, with `runpy`, a module loader such as `module_from_spec`, or `__subclasses__`;
- the method is not used as a value, in the class body or as `self.m` without a call;
- the name of the class is not bound in any scope around a call, by a type parameter either, and is not a private name such as `__Order`, which Python reads as another name inside a class; and `staticmethod` is the builtin;
- no code in the workspace may use the name by its spelling, such as `getattr(obj, "m")`.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on a method defined once in a class at the top level of the file; the method has a decorator, is a special method (`__len__`), or has no first positional parameter; or the class body uses its name (`not-an-instance-method`).
- The body uses `super` or `__class__` (`method-uses-class-context`).
- The new receiver name is not an identifier, the method already uses it, or the receiver is used inside an f-string or template string, which can show its source text (`receiver-name-taken`).
- A use of the method is not a call on `self` in the file of the class, unpacks `*` or `**`, would raise `TypeError`, passes a keyword named like the receiver, is in a scope that hides the class name, is in a class whose own name starts with two underscores, has parentheses around its first argument, or has a comment or line break before the name of the method (`call-not-convertible`).
- The class is not closed (`class-not-closed`).
- `staticmethod` might not be the builtin, because the module or class binds it or has a star import (`staticmethod-not-builtin`).
- Code may use the name by its spelling (`dynamic-access-possible`).

A call on another object, such as `other.total(2)`, is refused, because it might be `None` or an object of another class.

## Command

```shell
riktig-py make-method-static --experimental --workspace . --file src/order.py --at 5:9 --selection-pattern 'def (total)' --receiver-name order
```
