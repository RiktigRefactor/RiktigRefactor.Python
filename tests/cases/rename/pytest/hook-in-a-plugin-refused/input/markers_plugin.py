def pytest_configure(config):  # |pytest_configure
    config.addinivalue_line("markers", "slow: takes long")
