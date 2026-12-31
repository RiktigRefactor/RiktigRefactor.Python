class Target:
    J = 2


class Source:
    K = 1
    code = 3  # |code


class Quit(Target, SystemExit):
    pass


assert Quit("bye").code == "bye"
