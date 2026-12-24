import facade
import lib

assert lib.report() == "original"
mock_is_active = lib.describe(1) == "patched"
assert mock_is_active
