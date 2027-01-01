# Remove Empty Conditional

Deletes an `if` whose branches hold only `pass`, or the clauses at its end that do.
The clause at the cursor and all after it go away: on `if`, the whole statement; on `elif`, the rest of the chain; on `else`, only `else: pass`.
It is the inverse of [Introduce Empty Conditional](introduce-empty-conditional.md).
A comment in what goes away is dropped, with the warning `comment-lost`.

Whichever branch ran did nothing, so only evaluating the conditions could matter.
They must be [conditions that Introduce Empty Conditional accepts](introduce-empty-conditional.md#what-is-accepted), which run no code of the program, cannot raise, and assign nothing, unless an option accepts more:

| Option | A condition that may also go away | Warning |
| --- | --- | --- |
| `--allow-custom-equality` | `name == literal` for any local, assuming the equality of the builtin types | `custom-equality-assumed` |
| `--allow-unproven-boolean` | `name` or `name.attribute` alone, [assumed to be a plain boolean](introduce-empty-conditional.md#plain-booleans) | `boolean-assumed` |
| `--allow-fewer-evaluations` | Any; what evaluating it did, such as raise, no longer happens | `fewer-evaluations` |

It is also refused when a branch holds anything but `pass` (also `...` or a string), a string would become a docstring, or a removed condition has the only binding of a local (`:=`), the only `yield`, or the only `super()`.
