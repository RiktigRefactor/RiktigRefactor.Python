def is_running(first, second):
    return first < 4 and second < 4 and first + second < 6

def score(first, second):
    if is_running(first, second):
        return "running"
    return "endgame"


assert [score(1, 2), score(4, 2), score(3, 3)] == ["running", "endgame", "endgame"]
