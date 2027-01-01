# Replace Duplicate Function

Retargets every call of a duplicated function to the function being kept, and deletes the duplicate.
It is narrower than the specification's [Replace Duplicate Method with Call](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/replace-duplicate-method.md):

- Both are module-level functions of one file.
- Their syntax trees are equal except for their own names, so parameters and locals have the same names.
- The kept function comes first, with only definitions that run nothing between the two.

For a duplicated block, extract each copy with [Extract Non-capturing Lambda / IIFE](extract-iife.md), [move them to module level](move-to-module-level.md), and then use this.

Also refused: decorators, annotations, defaults that are not constants, bodies that define functions, classes, lambdas or generators, logging, a duplicate used as a value or from another file, dynamic access to either name, and any attribute or string that is spelled like the duplicate.
A public duplicate gives the warning [`visible-outside-workspace`](limitations.md#visible-outside-the-workspace).

The function to keep is a [further location](command-line.md#several-locations): `--keep-at`, or `keep` in a request.
