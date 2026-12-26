# RiktigRefactor for Python

Behavior-preserving refactorings for Python, built for AI agents: `riktig-py` refuses when it cannot prove that a change is safe.

It needs Node.js 22 or later, to install it, and Python 3.5 or later, to run it.

It checks a change against one version of Python: the one that the project names, or that you choose with `--python 3.8` or save as `python = "3.8"` in `[tool.riktig]` of `pyproject.toml`.
If your project targets several versions, it does not ensure that the changes are valid on all of them.

```shell
npm install -g riktig-py
riktig-py install
riktig-py rename --workspace . --file src/order.py --at 12:5 --new-name count --python 3.8
```

`riktig-py install` prints instructions to give your AI agent.

See the [main README](https://github.com/RiktigRefactor/RiktigRefactor.Python#readme) for details.
