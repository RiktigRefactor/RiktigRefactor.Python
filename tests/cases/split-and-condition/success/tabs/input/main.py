def check(a, b):
	if a and b:  # |if
		for n in (1, 2):
			a += n
	return a


assert check(1, 1) == 4
assert check(1, 0) == 1
