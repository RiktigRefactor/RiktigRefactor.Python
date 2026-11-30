try:
    import helper

    assert False, "expected the import in main to fail"
except ImportError:
    pass
