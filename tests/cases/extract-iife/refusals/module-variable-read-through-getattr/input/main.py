import observer

status = "old"
# [
status = "new"
seen = observer.status_of_main()
# ]
print(status, seen)
assert seen == "new"
