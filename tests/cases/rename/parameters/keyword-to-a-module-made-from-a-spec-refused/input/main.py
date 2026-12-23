import importlib.util
import pathlib


def load(path):
    spec = importlib.util.spec_from_file_location("plugin", str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


assert load(pathlib.Path(__file__).parent / "plugins" / "hello.py").run(times=2) == "hello hello "
