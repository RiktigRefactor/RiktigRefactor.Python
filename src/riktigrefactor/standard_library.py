"""The modules of the standard library of the Python that the workspace is checked against."""

from riktigrefactor import names_of_the_running_python
from riktigrefactor.probe_client import PROBE, is_moved

STANDARD_LIBRARY_MODULES = names_of_the_running_python.STANDARD_LIBRARY_MODULES
if PROBE is not None and is_moved("modules"):
    STANDARD_LIBRARY_MODULES = PROBE.standard_library_modules
