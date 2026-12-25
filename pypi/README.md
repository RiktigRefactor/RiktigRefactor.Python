# RiktigRefactor for Python

Behavior-preserving refactorings for Python, built for AI agents: `riktig-py` refuses when it cannot prove that a change is safe.

It needs Python 3.7 or later.

```shell
pip install riktigrefactor
riktig-py install
riktig-py rename --workspace . --file src/order.py --at 12:5 --new-name count
```

`riktig-py install` prints instructions to give your AI agent.

See the [main README](https://github.com/RiktigRefactor/RiktigRefactor.Python#readme) for details.
