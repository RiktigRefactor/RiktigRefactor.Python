log = []
for n in range(6):
    if n == 0:
        log.append("zero")
    elif n % 2 and n > 2: log.append(n)

assert log == ["zero", 3, 5]
