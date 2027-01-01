# Once Python 3.12 is the minimum

First, the probe for older targets: see [TODO.md](TODO.md#remaining-work).
Code marked † is about the checked project's Python, so the probe must answer for it before it goes.

## Delete

- `npm/older_python*.py`
- `syntax_trees_before_python_3_8.py`
- `f_string_positions.py`
- `import_positions.py`
- `strict_zip.py`: use `zip(strict=True)`
- `string_enum.py`: use `enum.StrEnum`
- `soft_keywords.py`: use `keyword.softkwlist`

## Shrink

- `syntax_trees.py`: the repairs for 3.9 and earlier
- `toml_values.py`, `names_in_build_files.py`: use only `tomllib`
- `standard_library.py` †: use `sys.stdlib_module_names`
- `newer_syntax.py`: keep only what is newer than 3.12
- `source_files.py`: use `Path.is_junction`

## Remove branches for older versions

- `comment_edits.py`
- `convert_to_instance_method.py`
- `implicit_submodules.py` †
- `library_of_the_running_python.py`
- `lost_comments.py`
- `names_looked_up.py` †
- `rename.py`
- `target_python.py`
- `type_hints.py`

## Elsewhere

- `requires-python`, CI jobs, `quick-check`, and tests for 3.5 to 3.11
- `explicit-override`: see [TODO.md](TODO.md#remaining-work)
