def extracted(x):
	if x > 1:
		y = x * 2
	else:
		y = 0
	return y

def compute(a):
	x = a + 1
	y = extracted(x)
	return y


assert compute(2) == 6
