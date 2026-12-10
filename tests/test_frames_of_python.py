import json
import subprocess
import sys
from pathlib import Path

from riktigrefactor.dynamic_access import _FRAME_ATTRIBUTES_REACHING_GLOBALS
from riktigrefactor.frames_of_python import ATTRIBUTES_GIVING_FRAMES, gives_frames


def test_the_sets_hold_all_that_the_running_python_gives_frames_or_variables_by() -> (
    None
):
    script = Path(__file__).with_name("derived_frames.py")
    output = subprocess.run(
        [sys.executable, "-I", str(script)], capture_output=True, text=True, check=True
    ).stdout
    derived = json.loads(output)
    assert [path for path in derived["functions"] if not gives_frames(path)] == []
    attributes = derived["attributes"]
    assert {
        name for name, kind in attributes.items() if kind == "locals"
    } - ATTRIBUTES_GIVING_FRAMES == set()
    assert {
        name for name, kind in attributes.items() if kind == "globals"
    } - _FRAME_ATTRIBUTES_REACHING_GLOBALS == set()
    assert {
        "inspect.stack",
        "inspect.getclosurevars",
        "traceback.walk_stack",
        "sys.settrace",
    } <= set(derived["functions"])
