def run():
    kept = 1  # |kept

    def read():
        return kept

    return read()


assert run() == 1
