def kind(command):
    match command:
        case "quit":  # ["quit"]
            return "stop"
        case _:
            return "go"


assert kind("quit") == "stop"
assert kind("run") == "go"
