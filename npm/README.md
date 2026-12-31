# RiktigRefactor for Python

Behavior-preserving refactorings for Python, built for AI agents: `riktig-py` refuses when it cannot prove that a change is safe.

Needs Node.js 22 or later to install, and Python 3.5 or later to run.

It checks a change against only one Python version: the one your project names, or `--python`.

```shell
npm install -g riktig-py
riktig-py install
riktig-py rename --workspace . --file src/order.py --at 12:5 --new-name count --python 3.8
```

Give what `riktig-py install` prints to your AI agent.
See the [main README](https://github.com/RiktigRefactor/RiktigRefactor.Python#readme).
