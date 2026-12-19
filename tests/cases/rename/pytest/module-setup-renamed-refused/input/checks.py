ran = []


def setup_module(module):  # |setup_module
    ran.append("setup")


def test_one():
    assert ran == ["setup"]
