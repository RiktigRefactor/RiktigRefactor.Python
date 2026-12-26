def run(items):
    state = "before"
    if items:
        # [
        while True:
            try:
                state = "tried"
                return items[0]
            finally:
                break
        # ]
    return state


assert [run([1]), run([])] == ["tried", "before"]
