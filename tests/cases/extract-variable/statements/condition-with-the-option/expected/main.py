def score(first, second):
    is_running = first < 4 and second < 4 and first + second < 6
    if is_running:
        return "running"
    return "endgame"


assert [score(1, 2), score(4, 2), score(3, 3)] == ["running", "endgame", "endgame"]
