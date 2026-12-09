import pytest


def shared(function):
    return pytest.fixture(function)
