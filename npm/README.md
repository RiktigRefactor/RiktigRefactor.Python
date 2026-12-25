# RiktigRefactor for Python

Behavior-preserving refactorings for Python, built for AI agents: `riktig-py` refuses when it cannot prove that a change is safe.

It needs Node.js 22 or later, to install it, and Python 3.5 or later, to run it.

```shell
npm install -g riktig-py
riktig-py install
riktig-py rename --workspace . --file src/order.py --at 12:5 --new-name count
```

`riktig-py install` prints instructions to give your AI agent.

See the [main README](https://github.com/RiktigRefactor/RiktigRefactor.Python#readme) for details.
