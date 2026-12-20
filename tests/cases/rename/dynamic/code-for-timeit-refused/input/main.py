import timeit

timeit.timeit("describe()", "from lib import describe", number=1)
print("done")
