calls = []


def run_twice():
    def test_step():  # |test_step
        calls.append(1)

    test_step()
    test_step()


def test_calls():
    assert calls == []
