from unittest import mock


def describe(patch_state):
    return "original"


def patch():
    mock.patch("facade.library.describe", lambda patch_state: "patched").start()
    return 1


def report():
    return describe(patch())  # [patch()]
